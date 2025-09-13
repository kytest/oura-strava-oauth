# Multi-Service OAuth Integration

A dockerized application with separate Flask services for OAuth 2.0 authentication with both Oura Ring and Strava APIs. Each service stores access tokens in a shared PostgreSQL database with proper timestamp tracking.

## Architecture

- **PostgreSQL Database**: Shared database storing tokens for both services
- **Oura Auth Service**: Port 8000 - OAuth integration with Oura Ring API
- **Strava Auth Service**: Port 8001 - OAuth integration with Strava API

## Prerequisites

- Docker and Docker Compose
- Oura Ring account and developer access
- Strava account and developer access

## Setup

### 1. Register Applications

#### Oura Ring Setup

1. Go to [Oura Cloud Developer Portal](https://cloud.ouraring.com/oauth/applications)
2. Sign in with your Oura account
3. Click "New Application" or "Create Application"
4. Fill in the application details:

   **Required Settings:**
   - **Application Name**: `Oura OAuth App` (or your preferred name)
   - **Redirect URI**: `http://localhost:8000/callback`
   - **Scopes**: Select the scopes you need:
     - `email` - Access to user's email
     - `personal` - Personal information
     - `daily` - Daily activity summaries
     - `heartrate` - Heart rate data
     - `workout` - Workout sessions
     - `tag` - Tags data
     - `session` - Session data
     - `spo2` - Blood oxygen data

5. After creating the application, note down:
   - **Client ID** (public identifier)
   - **Client Secret** (keep this secure)

#### Strava Setup

1. Go to [Strava Developers](https://www.strava.com/settings/api)
2. Sign in with your Strava account
3. Click "Create & Manage Your App"
4. Fill in the application details:

   **Required Settings:**
   - **Application Name**: `Strava OAuth App` (or your preferred name)
   - **Website**: `http://localhost:8001` (or your domain)
   - **Authorization Callback Domain**: `localhost`
   - **Authorization Callback URL**: `http://localhost:8001/callback`

5. After creating the application, note down:
   - **Client ID**
   - **Client Secret**

### 2. Configure Environment Variables

1. Create environment files for both services:
   ```bash
   cp oura/.env.example oura/.env
   cp strava/.env.example strava/.env
   ```

2. Edit `oura/.env`:
   ```bash
   # Oura OAuth Configuration
   OURA_CLIENT_ID=your_actual_oura_client_id_here
   OURA_CLIENT_SECRET=your_actual_oura_client_secret_here
   REDIRECT_URI=http://localhost:8000/callback

   # Flask Configuration
   SECRET_KEY=your_random_secret_key_here

   # Database Configuration (Docker handles this automatically)
   DATABASE_URL=postgresql://app_user:app_password@postgres:5432/app_db
   ```

3. Edit `strava/.env`:
   ```bash
   # Strava OAuth Configuration
   STRAVA_CLIENT_ID=your_actual_strava_client_id_here
   STRAVA_CLIENT_SECRET=your_actual_strava_client_secret_here
   REDIRECT_URI=http://localhost:8001/callback

   # Flask Configuration
   SECRET_KEY=your_random_secret_key_here

   # Database Configuration (Docker handles this automatically)
   DATABASE_URL=postgresql://app_user:app_password@postgres:5432/app_db
   ```

   **Important Notes:**
   - Generate secure SECRET_KEYs: `python -c "import secrets; print(secrets.token_hex(32))"`
   - Never commit `.env` files to version control

### 3. Run the Application

1. Build and start all containers:
   ```bash
   docker-compose up --build
   ```

2. Services will be available at:
   - **Oura Auth**: http://localhost:8000
   - **Strava Auth**: http://localhost:8001
   - **PostgreSQL**: port 5440 (external access)

## Usage

### Oura Authentication Flow

1. **Start Authentication**: Visit http://localhost:8000 and click "Authorize with Oura"
2. **Oura Login**: You'll be redirected to Oura's authorization page
3. **Grant Permissions**: Review and accept the requested permissions
4. **Return to App**: You'll be redirected back with a success message
5. **Test API**: Use the provided links to test API calls

#### Oura API Endpoints

- `GET /` - Home page with navigation
- `GET /auth` - Initiate OAuth flow
- `GET /callback` - OAuth callback handler
- `GET /tokens` - View all stored tokens with timestamps
- `GET /user-info` - Test API call to fetch user's personal info
- `GET /health` - Health check and database status

### Strava Authentication Flow

1. **Start Authentication**: Visit http://localhost:8001 and click "Authorize with Strava"
2. **Strava Login**: You'll be redirected to Strava's authorization page
3. **Grant Permissions**: Review and accept the requested permissions
4. **Return to App**: You'll be redirected back with athlete information
5. **Test API**: Use the provided links to test API calls

#### Strava API Endpoints

- `GET /` - Home page with navigation
- `GET /auth` - Initiate OAuth flow
- `GET /callback` - OAuth callback handler
- `GET /tokens` - View all stored tokens with timestamps
- `GET /athlete` - Test API call to fetch athlete information
- `GET /activities` - Fetch recent activities (last 10)
- `GET /health` - Health check and database status

### Database Schema

#### Oura Tokens (`oura_tokens` table)
- `access_token` - OAuth access token
- `refresh_token` - OAuth refresh token (if available)
- `expires_at` - Token expiration timestamp
- `expires_in` - Token lifetime in seconds
- `created_at` - When token was first stored
- `updated_at` - When token was last updated
- `scopes` - Granted permissions
- `user_id` - Internal user identifier

#### Strava Tokens (`strava_tokens` table)
- `access_token` - OAuth access token
- `refresh_token` - OAuth refresh token (always provided)
- `expires_at` - Token expiration timestamp
- `expires_in` - Token lifetime in seconds (6 hours)
- `created_at` - When token was first stored
- `updated_at` - When token was last updated
- `scopes` - Granted permissions
- `athlete_id` - Strava athlete ID
- `athlete_username` - Strava username
- `athlete_firstname` - Athlete's first name
- `athlete_lastname` - Athlete's last name

## Key Differences Between Services

### Oura
- Tokens have longer expiration times
- Refresh tokens may not always be provided
- User identification via internal user_id
- Focuses on health and sleep data

### Strava
- Tokens expire every 6 hours
- Always provides refresh tokens
- User identification via athlete_id from Strava
- Automatic token refresh implemented
- Focuses on athletic activities and performance data

## Troubleshooting

### Common Issues

1. **Client ID not configured**
   - Ensure your `.env` files have the correct client IDs

2. **Invalid redirect_uri**
   - Verify redirect URIs match exactly:
     - Oura: `http://localhost:8000/callback`
     - Strava: `http://localhost:8001/callback`

3. **Database connection failed**
   - Check containers: `docker-compose ps`
   - View logs: `docker-compose logs postgres`

4. **Port conflicts**
   - Ensure ports 8000, 8001, and 5440 are available
   - Modify docker-compose.yml if needed

### Development

View database contents:
```bash
docker-compose exec postgres psql -U app_user -d app_db
\dt                             # List tables
SELECT * FROM oura_tokens;      # View Oura tokens
SELECT * FROM strava_tokens;    # View Strava tokens
```

Stop services:
```bash
docker-compose down
```

Reset database:
```bash
docker-compose down -v  # Removes volumes
docker-compose up --build
```

## Security Notes

- Never commit `.env` files to version control
- Keep Client Secrets secure and never expose them in client-side code
- Both applications use CSRF protection via the `state` parameter
- Tokens are stored securely in PostgreSQL with proper timestamps
- Strava tokens are automatically refreshed when needed

## API Documentation

- **Oura API**: https://cloud.ouraring.com/docs
- **Strava API**: https://developers.strava.com/docs/