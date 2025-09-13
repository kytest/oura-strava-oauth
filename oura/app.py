from flask import Flask, request, redirect, url_for, session, jsonify
from flask_sqlalchemy import SQLAlchemy
import requests
import secrets
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', secrets.token_hex(16))

# Database configuration - uses PostgreSQL from docker-compose
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'postgresql://app_user:app_password@postgres:5432/app_db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# Oura OAuth configuration
OURA_CLIENT_ID = os.environ.get('OURA_CLIENT_ID')
OURA_CLIENT_SECRET = os.environ.get('OURA_CLIENT_SECRET')
REDIRECT_URI = os.environ.get('REDIRECT_URI', 'http://localhost:8000/callback')

OURA_AUTHORIZE_URL = 'https://cloud.ouraring.com/oauth/authorize'
OURA_TOKEN_URL = 'https://api.ouraring.com/oauth/token'

# Database Models
class OuraToken(db.Model):
    __tablename__ = 'oura_tokens'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(100), unique=True, nullable=False)
    access_token = db.Column(db.Text, nullable=False)
    refresh_token = db.Column(db.Text)
    token_type = db.Column(db.String(50), default='Bearer')
    expires_at = db.Column(db.DateTime)
    expires_in = db.Column(db.Integer)
    scopes = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

@app.route('/')
def index():
    return '''
    <h1>Oura OAuth Integration</h1>
    <p><a href="/auth">Authorize with Oura</a></p>
    <p><a href="/tokens">View Stored Tokens</a></p>
    <p><a href="/user-info">Get User Info</a></p>
    '''

@app.route('/auth')
def authorize():
    if not OURA_CLIENT_ID:
        return 'OURA_CLIENT_ID not configured', 500

    state = secrets.token_urlsafe(32)
    session['oauth_state'] = state

    auth_params = {
        'response_type': 'code',
        'client_id': OURA_CLIENT_ID,
        'redirect_uri': REDIRECT_URI,
        'scope': 'email personal daily heartrate workout tag session spo2',
        'state': state
    }

    auth_url = f"{OURA_AUTHORIZE_URL}?" + "&".join([f"{k}={v}" for k, v in auth_params.items()])
    return redirect(auth_url)

@app.route('/callback')
def callback():
    code = request.args.get('code')
    state = request.args.get('state')

    if not code:
        return 'Authorization failed: No code received', 400

    if state != session.get('oauth_state'):
        return 'Authorization failed: Invalid state parameter', 400

    token_data = {
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': REDIRECT_URI,
        'client_id': OURA_CLIENT_ID,
        'client_secret': OURA_CLIENT_SECRET
    }

    try:
        response = requests.post(OURA_TOKEN_URL, data=token_data)

        if response.status_code != 200:
            return f'Token exchange failed: {response.text}', 400

        token_info = response.json()

        # Calculate expiration datetime
        expires_in = token_info.get('expires_in')
        expires_at = None
        if expires_in:
            expires_at = datetime.utcnow() + timedelta(seconds=expires_in)

        # Store token with timestamps
        user_id = session.get('user_id', f'user_{secrets.token_hex(8)}')
        session['user_id'] = user_id

        existing_token = OuraToken.query.filter_by(user_id=user_id).first()
        if existing_token:
            existing_token.access_token = token_info['access_token']
            existing_token.refresh_token = token_info.get('refresh_token')
            existing_token.token_type = token_info.get('token_type', 'Bearer')
            existing_token.expires_at = expires_at
            existing_token.expires_in = expires_in
            existing_token.scopes = token_info.get('scope')
            existing_token.updated_at = datetime.utcnow()
        else:
            new_token = OuraToken(
                user_id=user_id,
                access_token=token_info['access_token'],
                refresh_token=token_info.get('refresh_token'),
                token_type=token_info.get('token_type', 'Bearer'),
                expires_at=expires_at,
                expires_in=expires_in,
                scopes=token_info.get('scope'),
                created_at=datetime.utcnow()
            )
            db.session.add(new_token)

        db.session.commit()

        return f'''
        <h1>Authorization Successful!</h1>
        <p>Token stored for user: {user_id}</p>
        <p>Expires at: {expires_at}</p>
        <p>Scopes: {token_info.get('scope')}</p>
        <p><a href="/tokens">View stored tokens</a></p>
        <p><a href="/user-info">Test API call</a></p>
        '''

    except Exception as e:
        return f'Error during token exchange: {str(e)}', 500

@app.route('/tokens')
def view_tokens():
    tokens = OuraToken.query.all()
    result = []

    for token in tokens:
        result.append({
            'id': token.id,
            'user_id': token.user_id,
            'token_type': token.token_type,
            'expires_at': token.expires_at.isoformat() if token.expires_at else None,
            'expires_in': token.expires_in,
            'scopes': token.scopes,
            'created_at': token.created_at.isoformat(),
            'updated_at': token.updated_at.isoformat(),
            'has_refresh_token': bool(token.refresh_token)
        })

    return jsonify({
        'total_tokens': len(result),
        'tokens': result
    })

@app.route('/user-info')
def user_info():
    user_id = session.get('user_id')
    if not user_id:
        return 'No user session. Please authorize first.', 401

    token = OuraToken.query.filter_by(user_id=user_id).first()
    if not token:
        return 'No token found. Please authorize first.', 401

    # Check if token is expired
    if token.expires_at and datetime.utcnow() > token.expires_at:
        return 'Token expired. Please re-authorize.', 401

    headers = {'Authorization': f'{token.token_type} {token.access_token}'}

    try:
        response = requests.get('https://api.ouraring.com/v2/usercollection/personal_info', headers=headers)

        if response.status_code == 200:
            return jsonify({
                'user_info': response.json(),
                'token_info': {
                    'user_id': token.user_id,
                    'expires_at': token.expires_at.isoformat() if token.expires_at else None,
                    'scopes': token.scopes
                }
            })
        else:
            return f'API request failed: {response.text}', response.status_code

    except Exception as e:
        return f'Error making API request: {str(e)}', 500

@app.route('/health')
def health():
    try:
        db.session.execute(db.text('SELECT 1'))
        token_count = OuraToken.query.count()
        return jsonify({
            'status': 'healthy',
            'database': 'connected',
            'stored_tokens': token_count
        })
    except Exception as e:
        return jsonify({
            'status': 'unhealthy',
            'database': 'disconnected',
            'error': str(e)
        }), 500

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        print("Database tables created successfully")

    app.run(host='0.0.0.0', port=8000, debug=True)