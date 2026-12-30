"""
Setup script for easy project initialization.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main():
    """Run setup steps for the bot."""
    print("🤖 Discord Bot Template Setup")
    print("=" * 50)

    # Check Python version
    if sys.version_info < (3, 11, 0):  # noqa: UP036 (this script may be run with an older Python)
        print("❌ Python 3.11 or higher is required!")
        print(f"   Current version: {sys.version}")
        sys.exit(1)
    print(f"✅ Python version: {sys.version.split()[0]}")

    # Create .env if it doesn't exist
    env_path = PROJECT_ROOT / ".env"
    env_example_path = PROJECT_ROOT / ".env.example"

    if not env_path.exists() and env_example_path.exists():
        print("\n📝 Creating .env file from .env.example...")
        shutil.copyfile(env_example_path, env_path)
        print("✅ .env file created")
        print("⚠️  Don't forget to add your DISCORD_TOKEN!")
    elif env_path.exists():
        print("\n✅ .env file already exists")
    else:
        print("\n❌ .env.example not found!")

    # Create required directories
    print("\n📁 Creating required directories...")
    directories = ["logs", "data"]
    for directory in directories:
        (PROJECT_ROOT / directory).mkdir(exist_ok=True)
        print(f"✅ {directory}/")

    # Check if virtual environment is active
    print("\n🔍 Checking virtual environment...")
    if hasattr(sys, "real_prefix") or (hasattr(sys, "base_prefix") and sys.base_prefix != sys.prefix):
        print("✅ Virtual environment is active")
    else:
        print("⚠️  No virtual environment detected")
        print("   Recommendation: Create one with 'python -m venv .venv'")

    # Check dependencies
    print("\n📦 Checking dependencies...")
    try:
        import discord

        print(f"✅ discord.py {discord.__version__} installed")
    except ImportError:
        print("❌ discord.py not installed")
        print("   Run: pip install -r requirements.txt")
        print("   For development (tests, linters): pip install -r requirements-dev.txt")

    print("\n" + "=" * 50)
    print("✨ Setup complete!")
    print("\nNext steps:")
    print("1. Edit .env and add your DISCORD_TOKEN")
    print("2. Install dependencies: pip install -r requirements.txt (or requirements-dev.txt for development)")
    print("3. Run the bot: python main.py")
    print("\n📚 For more information, see README.md")


if __name__ == "__main__":
    main()
