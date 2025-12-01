# Token Support Across Frameworks

DevGuardian now supports **automatic token extraction and management** for multiple frameworks and authentication types.

## Supported Frameworks & Token Types

### 1. **Django (Python)**
- **CSRF Token**: `csrftoken` cookie → `X-CSRFToken` header
- **Session Token**: `sessionid` cookie
- **JWT Token**: From login response body
- **Auto-detection**: ✅ Yes

### 2. **Flask (Python)**
- **CSRF Token**: `csrf_token` cookie (Flask-WTF) → `X-CSRFToken` header
- **Session Token**: `session` cookie
- **JWT Token**: From login response body
- **Auto-detection**: ✅ Yes

### 3. **FastAPI (Python)**
- **CSRF Token**: Generic CSRF token support
- **JWT Token**: From login response body
- **OAuth2 Token**: From login response body
- **Auto-detection**: ✅ Yes

### 4. **Express.js (Node.js)**
- **CSRF Token**: `_csrf` cookie (csurf middleware) → `X-CSRF-Token` header
- **Session Token**: `connect.sid` cookie
- **JWT Token**: From login response body
- **Auto-detection**: ✅ Yes

### 5. **Ruby on Rails**
- **CSRF Token**: `csrf-token` cookie → `X-CSRF-Token` header
- **Session Token**: `_session_id` cookie
- **JWT Token**: From login response body
- **Auto-detection**: ✅ Yes

### 6. **ASP.NET Core**
- **CSRF Token**: `__RequestVerificationToken` cookie → `X-CSRF-TOKEN` header
- **Session Token**: `.AspNetCore.Session` cookie
- **JWT Token**: From login response body
- **OAuth2 Token**: From login response body
- **Auto-detection**: ✅ Yes

### 7. **Laravel (PHP)**
- **CSRF Token**: `XSRF-TOKEN` cookie → `X-CSRF-TOKEN` header
- **Session Token**: `laravel_session` cookie
- **JWT Token**: From login response body
- **Auto-detection**: ✅ Yes

### 8. **Spring Boot (Java)**
- **CSRF Token**: `XSRF-TOKEN` cookie → `X-CSRF-TOKEN` header
- **JWT Token**: From login response body
- **OAuth2 Token**: From login response body
- **Auto-detection**: ✅ Yes

## Token Types Supported

### 1. **CSRF Tokens**
Protection against Cross-Site Request Forgery attacks.

**Supported Frameworks:**
- Django, Flask, FastAPI, Express, Rails, ASP.NET, Laravel, Spring Boot

**How It Works:**
1. Makes GET request to retrieve CSRF cookie
2. Extracts token from Set-Cookie header
3. Includes token in headers for POST/PUT/PATCH/DELETE requests

**Header Names (Framework-Specific):**
- Django: `X-CSRFToken`
- Flask: `X-CSRFToken`
- FastAPI/Express/Rails: `X-CSRF-Token`
- ASP.NET/Laravel/Spring: `X-CSRF-TOKEN`

### 2. **JWT Tokens**
JSON Web Tokens for stateless authentication.

**Extraction:**
- From response body fields: `token`, `access_token`, `jwt_token`, `jwt`, `accessToken`
- From `Authorization: Bearer <token>` header
- Auto-extracted from login responses

**Usage:**
- Added to `Authorization: Bearer <token>` header
- Default expiry: 1 hour (configurable)

### 3. **OAuth2 Tokens**
OAuth2 access tokens.

**Extraction:**
- From response body fields: `oauth_token`, `oauthToken`, `access_token`
- Auto-extracted from login responses

**Usage:**
- Added to `Authorization: Bearer <token>` header
- Default expiry: 1 hour (configurable)

### 4. **Bearer Tokens**
Generic bearer tokens.

**Extraction:**
- From response body fields: `bearer_token`, `bearerToken`
- From `Authorization: Bearer <token>` header
- Auto-extracted from login responses

**Usage:**
- Added to `Authorization: Bearer <token>` header

### 5. **Session Tokens**
Server-side session identifiers.

**Supported Cookie Names:**
- Django: `sessionid`
- Flask: `session`
- Rails: `_session_id`
- ASP.NET: `.AspNetCore.Session`
- Laravel: `laravel_session`
- Express: `connect.sid`

**Extraction:**
- From Set-Cookie headers
- Auto-extracted from login responses

### 6. **API Keys**
API key authentication.

**Extraction:**
- From response body: `api_key`, `apikey`
- From `X-API-Key` header
- From `Authorization: Token <key>` header

**Usage:**
- Added to `X-API-Key` header

## Automatic Token Extraction

DevGuardian automatically extracts tokens from login responses by checking:

1. **Response Body Fields:**
   ```json
   {
     "token": "...",
     "access_token": "...",
     "jwt_token": "...",
     "oauth_token": "...",
     "api_key": "..."
   }
   ```

2. **Response Headers:**
   - `Authorization: Bearer <token>`
   - `X-API-Key: <key>`

3. **Set-Cookie Headers:**
   - CSRF tokens (framework-specific cookie names)
   - Session tokens (framework-specific cookie names)

## Framework Detection

Token extraction is **framework-aware**:

1. **Detects framework** from config or static analysis
2. **Uses framework-specific** cookie names and header names
3. **Falls back to generic** extraction for unknown frameworks

## Configuration

You can also manually configure tokens in `devguardian.yaml`:

```yaml
backend:
  tokens:
    csrf_token: "your-csrf-token"
    jwt_token: "your-jwt-token"
    bearer_token: "your-bearer-token"
    custom_tokens:
      api_key:
        value: "your-api-key"
        header: "X-API-Key"
        expiry_seconds: 3600
```

## Auto-Authentication Flow

1. **Discover endpoints** (finds login endpoints automatically)
2. **Detect framework** (Django, Flask, etc.)
3. **Get CSRF token** (if framework requires it)
4. **Try login** with common credentials
5. **Extract all tokens** from login response:
   - JWT tokens
   - OAuth2 tokens
   - CSRF tokens
   - Session tokens
   - API keys
6. **Use tokens** for all subsequent requests

## Example: Multi-Token Extraction

When a login endpoint returns:

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "dGhpcyBpcyBhIHJlZnJlc2g...",
  "csrf_token": "abc123xyz",
  "user": {...}
}
```

And sets cookies:
```
Set-Cookie: sessionid=xyz789; Path=/
Set-Cookie: csrftoken=def456; Path=/
```

DevGuardian will extract:
- ✅ JWT token: `eyJhbGciOiJIUzI1NiIs...`
- ✅ CSRF token: `def456` (from cookie)
- ✅ Session token: `xyz789` (from cookie)

All tokens are automatically used in subsequent API requests!

## Benefits

1. **Framework-Agnostic**: Works with any framework
2. **Automatic**: No manual token configuration needed
3. **Comprehensive**: Extracts all token types
4. **Smart**: Framework-specific handling
5. **Flexible**: Manual override available

## Future Enhancements

- [ ] Token refresh for expired tokens
- [ ] OAuth2 flow support (authorization code, client credentials)
- [ ] API key rotation
- [ ] Token caching across test runs
- [ ] Multi-user token management

