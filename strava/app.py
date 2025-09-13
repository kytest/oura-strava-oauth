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

# Strava OAuth configuration
STRAVA_CLIENT_ID = os.environ.get('STRAVA_CLIENT_ID')
STRAVA_CLIENT_SECRET = os.environ.get('STRAVA_CLIENT_SECRET')
REDIRECT_URI = os.environ.get('REDIRECT_URI', 'http://localhost:8001/callback')

STRAVA_AUTHORIZE_URL = 'https://www.strava.com/oauth/authorize'
STRAVA_TOKEN_URL = 'https://www.strava.com/oauth/token'

# Database Models
class StravaToken(db.Model):
    __tablename__ = 'strava_tokens'

    id = db.Column(db.Integer, primary_key=True)
    athlete_id = db.Column(db.String(100), unique=True, nullable=False)
    access_token = db.Column(db.Text, nullable=False)
    refresh_token = db.Column(db.Text, nullable=False)
    token_type = db.Column(db.String(50), default='Bearer')
    expires_at = db.Column(db.DateTime)
    expires_in = db.Column(db.Integer)
    scopes = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Athlete info from token response
    athlete_username = db.Column(db.String(100))
    athlete_firstname = db.Column(db.String(100))
    athlete_lastname = db.Column(db.String(100))

@app.route('/')
def index():
    return '''
    <h1>Strava OAuth Integration</h1>
    <p><a href="/auth">Authorize with Strava</a></p>
    <p><a href="/tokens">View Stored Tokens</a></p>
    <p><a href="/athlete">Get Athlete Info</a></p>
    <p><a href="/activities">Get Recent Activities</a></p>
    '''

@app.route('/auth')
def authorize():
    if not STRAVA_CLIENT_ID:
        return 'STRAVA_CLIENT_ID not configured', 500

    state = secrets.token_urlsafe(32)
    session['oauth_state'] = state

    auth_params = {
        'client_id': STRAVA_CLIENT_ID,
        'response_type': 'code',
        'redirect_uri': REDIRECT_URI,
        'approval_prompt': 'force',
        'scope': 'read,activity:read_all,profile:read_all',
        'state': state
    }

    auth_url = f"{STRAVA_AUTHORIZE_URL}?" + "&".join([f"{k}={v}" for k, v in auth_params.items()])
    return redirect(auth_url)

@app.route('/callback')
def callback():
    code = request.args.get('code')
    state = request.args.get('state')
    error = request.args.get('error')

    if error:
        return f'Authorization failed: {error}', 400

    if not code:
        return 'Authorization failed: No code received', 400

    if state != session.get('oauth_state'):
        return 'Authorization failed: Invalid state parameter', 400

    token_data = {
        'client_id': STRAVA_CLIENT_ID,
        'client_secret': STRAVA_CLIENT_SECRET,
        'code': code,
        'grant_type': 'authorization_code'
    }

    try:
        response = requests.post(STRAVA_TOKEN_URL, data=token_data)

        if response.status_code != 200:
            return f'Token exchange failed: {response.text}', 400

        token_info = response.json()

        # Calculate expiration datetime
        expires_at = datetime.utcfromtimestamp(token_info['expires_at'])

        # Extract athlete information
        athlete = token_info.get('athlete', {})
        athlete_id = str(athlete.get('id'))

        # Store token with timestamps
        existing_token = StravaToken.query.filter_by(athlete_id=athlete_id).first()
        if existing_token:
            existing_token.access_token = token_info['access_token']
            existing_token.refresh_token = token_info['refresh_token']
            existing_token.token_type = token_info['token_type']
            existing_token.expires_at = expires_at
            existing_token.expires_in = token_info['expires_in']
            existing_token.scopes = token_info.get('scope', 'read,activity:read_all,profile:read_all')
            existing_token.updated_at = datetime.utcnow()
            existing_token.athlete_username = athlete.get('username')
            existing_token.athlete_firstname = athlete.get('firstname')
            existing_token.athlete_lastname = athlete.get('lastname')
        else:
            new_token = StravaToken(
                athlete_id=athlete_id,
                access_token=token_info['access_token'],
                refresh_token=token_info['refresh_token'],
                token_type=token_info['token_type'],
                expires_at=expires_at,
                expires_in=token_info['expires_in'],
                scopes=token_info.get('scope', 'read,activity:read_all,profile:read_all'),
                athlete_username=athlete.get('username'),
                athlete_firstname=athlete.get('firstname'),
                athlete_lastname=athlete.get('lastname'),
                created_at=datetime.utcnow()
            )
            db.session.add(new_token)

        db.session.commit()
        session['athlete_id'] = athlete_id

        return f'''
        <h1>Authorization Successful!</h1>
        <p>Token stored for athlete: {athlete.get('firstname', '')} {athlete.get('lastname', '')}</p>
        <p>Athlete ID: {athlete_id}</p>
        <p>Expires at: {expires_at}</p>
        <p>Scopes: {token_info.get('scope', 'read,activity:read_all,profile:read_all')}</p>
        <p><a href="/tokens">View stored tokens</a></p>
        <p><a href="/athlete">Test API call</a></p>
        '''

    except Exception as e:
        return f'Error during token exchange: {str(e)}', 500

@app.route('/tokens')
def view_tokens():
    tokens = StravaToken.query.all()
    result = []

    for token in tokens:
        result.append({
            'id': token.id,
            'athlete_id': token.athlete_id,
            'athlete_name': f"{token.athlete_firstname or ''} {token.athlete_lastname or ''}".strip(),
            'athlete_username': token.athlete_username,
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

def refresh_token_if_needed(token):
    """Refresh token if it's expired or about to expire"""
    if token.expires_at and datetime.utcnow() >= token.expires_at - timedelta(minutes=5):
        refresh_data = {
            'client_id': STRAVA_CLIENT_ID,
            'client_secret': STRAVA_CLIENT_SECRET,
            'refresh_token': token.refresh_token,
            'grant_type': 'refresh_token'
        }

        response = requests.post(STRAVA_TOKEN_URL, data=refresh_data)
        if response.status_code == 200:
            new_token_info = response.json()
            token.access_token = new_token_info['access_token']
            token.refresh_token = new_token_info['refresh_token']
            token.expires_at = datetime.utcfromtimestamp(new_token_info['expires_at'])
            token.expires_in = new_token_info['expires_in']
            token.updated_at = datetime.utcnow()
            db.session.commit()
            return True
        return False
    return True

@app.route('/athlete')
def athlete_info():
    athlete_id = session.get('athlete_id')
    if not athlete_id:
        return 'No athlete session. Please authorize first.', 401

    token = StravaToken.query.filter_by(athlete_id=athlete_id).first()
    if not token:
        return 'No token found. Please authorize first.', 401

    # Refresh token if needed
    if not refresh_token_if_needed(token):
        return 'Token refresh failed. Please re-authorize.', 401

    headers = {'Authorization': f'{token.token_type} {token.access_token}'}

    try:
        response = requests.get('https://www.strava.com/api/v3/athlete', headers=headers)

        if response.status_code == 200:
            return jsonify({
                'athlete_info': response.json(),
                'token_info': {
                    'athlete_id': token.athlete_id,
                    'expires_at': token.expires_at.isoformat() if token.expires_at else None,
                    'scopes': token.scopes
                }
            })
        else:
            return f'API request failed: {response.text}', response.status_code

    except Exception as e:
        return f'Error making API request: {str(e)}', 500

@app.route('/activities')
def recent_activities():
    athlete_id = session.get('athlete_id')
    if not athlete_id:
        return 'No athlete session. Please authorize first.', 401

    token = StravaToken.query.filter_by(athlete_id=athlete_id).first()
    if not token:
        return 'No token found. Please authorize first.', 401

    # Refresh token if needed
    if not refresh_token_if_needed(token):
        return 'Token refresh failed. Please re-authorize.', 401

    headers = {'Authorization': f'{token.token_type} {token.access_token}'}

    try:
        # Get last 10 activities
        response = requests.get('https://www.strava.com/api/v3/athlete/activities?per_page=10', headers=headers)

        if response.status_code == 200:
            return jsonify({
                'activities': response.json(),
                'token_info': {
                    'athlete_id': token.athlete_id,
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
        token_count = StravaToken.query.count()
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