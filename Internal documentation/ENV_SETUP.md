# DevGuardian Environment Variables Setup

## Quick Setup

1. **Copy the example file:**
   ```bash
   cp .env.example .env
   ```

2. **Edit `.env` with your values:**
   ```bash
   # Minimum required for AI features
   OPENAI_API_KEY=sk-your-actual-key-here
   ```

3. **Load environment variables:**
   
   **Windows PowerShell:**
   ```powershell
   # Load .env file (requires python-dotenv)
   pip install python-dotenv
   # Then in your script or shell:
   Get-Content .env | ForEach-Object {
       if ($_ -match '^([^#][^=]+)=(.*)$') {
           [Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process')
       }
   }
   ```
   
   **Windows CMD:**
   ```cmd
   # Manual loading
   set OPENAI_API_KEY=sk-your-key-here
   ```
   
   **Linux/Mac:**
   ```bash
   # Using python-dotenv
   pip install python-dotenv
   export $(cat .env | xargs)
   ```

## Required Variables

### For AI Features (Backend Engine)
```bash
OPENAI_API_KEY=sk-your-openai-api-key
```
**Required if:**
- Using AI-assisted payload generation
- Using AI schema inference
- `backend.ai_enabled: true` in config

**How to get:**
1. Go to https://platform.openai.com/api-keys
2. Create a new API key
3. Copy and paste into `.env`

## Optional Variables

### Database Override
```bash
# Override database URL from config
DEVGUARDIAN_DATABASE__URL=postgresql+asyncpg://user:pass@localhost:5432/dbname
```

### Backend Configuration Override
```bash
DEVGUARDIAN_BACKEND__BASE_URL=http://localhost:3000
DEVGUARDIAN_BACKEND__AI_ENABLED=true
```

### Frontend Configuration Override
```bash
DEVGUARDIAN_FRONTEND__SERVER_URL=http://localhost:5173
DEVGUARDIAN_FRONTEND__HEADLESS=true
```

### Full-Stack Configuration Override
```bash
DEVGUARDIAN_FULLSTACK__FRONTEND_URL=http://localhost:5173
DEVGUARDIAN_FULLSTACK__BACKEND_URL=http://localhost:3000
```

### Logging
```bash
DEVGUARDIAN_VERBOSE=true
DEVGUARDIAN_DATABASE__ECHO=true  # Log SQL queries
```

## Environment Variable Naming Convention

DevGuardian uses the `DEVGUARDIAN_` prefix with double underscores (`__`) for nested config keys:

- Config: `database.url` → Env: `DEVGUARDIAN_DATABASE__URL`
- Config: `backend.base_url` → Env: `DEVGUARDIAN_BACKEND__BASE_URL`
- Config: `frontend.headless` → Env: `DEVGUARDIAN_FRONTEND__HEADLESS`

## Using .env Files

### Option 1: Manual Loading (Windows)
```powershell
# Set variables manually
$env:OPENAI_API_KEY="sk-your-key"
```

### Option 2: python-dotenv (Recommended)
```bash
# Install
pip install python-dotenv

# In your code or shell
python -c "from dotenv import load_dotenv; load_dotenv()"
```

### Option 3: Export (Linux/Mac)
```bash
export $(cat .env | grep -v '^#' | xargs)
```

## Example .env File

```bash
# Minimum setup for full functionality
OPENAI_API_KEY=sk-proj-abc123xyz789

# Optional: Override config values
DEVGUARDIAN_BACKEND__BASE_URL=http://localhost:3000
DEVGUARDIAN_FRONTEND__SERVER_URL=http://localhost:5173
DEVGUARDIAN_VERBOSE=true
```

## Verification

Test that your environment variables are loaded:

```bash
# Windows PowerShell
echo $env:OPENAI_API_KEY

# Windows CMD
echo %OPENAI_API_KEY%

# Linux/Mac
echo $OPENAI_API_KEY
```

## Security Notes

⚠️ **Important:**
- Never commit `.env` files to version control
- Add `.env` to your `.gitignore`
- Use environment variables in CI/CD instead of files
- Rotate API keys regularly

## CI/CD Setup

### GitHub Actions
```yaml
env:
  OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
```

### GitLab CI
```yaml
variables:
  OPENAI_API_KEY: $OPENAI_API_KEY  # Set in CI/CD variables
```

## Troubleshooting

**Issue:** "OpenAI API key required"
- **Solution:** Make sure `OPENAI_API_KEY` is set in your environment
- **Check:** Run `echo $env:OPENAI_API_KEY` (PowerShell) or `echo $OPENAI_API_KEY` (bash)

**Issue:** Config overrides not working
- **Solution:** Use double underscores (`__`) for nested keys: `DEVGUARDIAN_BACKEND__BASE_URL`
- **Check:** Variable names are case-sensitive

**Issue:** Variables not loading from .env
- **Solution:** Install `python-dotenv` and load explicitly, or set variables manually

