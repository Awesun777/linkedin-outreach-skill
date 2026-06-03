#!/bin/bash
# One-time setup for LinkedIn outreach agent

set -e

echo "=== LinkedIn Outreach Agent Setup ==="

# 1. Check Python
if ! command -v python3 &>/dev/null; then
  echo "ERROR: python3 not found. Install via: brew install python"
  exit 1
fi

# 2. Install Python dependencies
echo "Installing Python dependencies..."
pip3 install anthropic pyautogui pyobjc-framework-Quartz 2>/dev/null || \
  pip3 install anthropic pyautogui

# 3. Install Playwright (optional fallback)
# pip3 install playwright && playwright install chromium

# 4. Check ANTHROPIC_API_KEY
if [ -z "$ANTHROPIC_API_KEY" ]; then
  echo ""
  echo "WARNING: ANTHROPIC_API_KEY is not set."
  echo "Add this to your ~/.zshrc:"
  echo '  export ANTHROPIC_API_KEY="sk-ant-api03-..."'
  echo "Then run: source ~/.zshrc"
else
  echo "ANTHROPIC_API_KEY: found ✓"
fi

# 5. macOS accessibility permission check
echo ""
echo "IMPORTANT: macOS requires Accessibility permission for mouse/keyboard control."
echo "Go to: System Settings → Privacy & Security → Accessibility"
echo "Add Terminal (or iTerm2) to the allowed list."

# 6. Make agent executable
chmod +x "$(dirname "$0")/linkedin_agent.py"

echo ""
echo "=== Setup complete ==="
echo "Run the agent with:"
echo "  python3 ~/.claude/scripts/linkedin_agent.py <linkedin-url>"
echo "  python3 ~/.claude/scripts/linkedin_agent.py <linkedin-url> --posts"
