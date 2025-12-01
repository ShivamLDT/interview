from typing import Dict, Any

DEFAULT_CONFIG: Dict[str, Any] = {
    "project_name": "devguardian-project",
    "version": "1.0.0",
    "output_dir": ".devguardian",
    "verbose": False,
    "database": {
        "url": "sqlite:///.devguardian/devguardian.db",
        "echo": False,
    },
    "storage": {
        "type": "local",
        "local_path": ".devguardian/artifacts",
    },
    "ai": {
        "provider": "openai",
        "model": "gpt-4",
        "enabled": False,
    },
}

DEFAULT_BACKEND_CONFIG: Dict[str, Any] = {
    "timeout": 30,
    "headers": {},
    "discovery": {
        "enabled": True,
        "methods": ["GET", "POST", "PUT", "DELETE", "PATCH"],
    },
    "ai_enabled": False,
}

DEFAULT_FRONTEND_CONFIG: Dict[str, Any] = {
    "browsers": ["chromium"],
    "viewports": [
        {"width": 1920, "height": 1080},
        {"width": 1366, "height": 768},
        {"width": 375, "height": 667},  # Mobile
    ],
    "screenshot_dir": ".devguardian/screenshots",
    "git_analysis": True,
}

DEFAULT_FULLSTACK_CONFIG: Dict[str, Any] = {
    "flows": [],
}

