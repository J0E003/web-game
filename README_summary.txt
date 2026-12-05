# README Summary

**Main Heading:** Local AI Code Agent (Windows)

**Project Purpose:**
- Provides a local-first desktop agent for coding, running, hosting, debugging, browsing, inspecting, and authorized security testing.
- Supports multiple LLM providers (local Ollama, OpenAI‑compatible, Anthropic) with live switching.
- Offers a rich set of 44 tools for code, run/host/debug, web, system, and security operations.

**Installation / Setup Commands:**
- Requirements: Windows 10/11 x64, Python 3.11/3.12, Ollama (optional).
- Quick start (development):
  ```powershell
  cd E:\CodingProjects\LocalQwenCodeAgent
  py -3.11 -m venv .venv
  .\.venv\Scripts\Activate.ps1
  python .\src\app.py
  ```
- Build Windows app and installer:
  ```powershell
  Set-ExecutionPolicy -Scope Process Bypass
  .\scripts\build_windows.ps1
  ```

**Test Command:**
- Run unit tests:
  ```powershell
  py -3.11 -m unittest discover -s tests -v
  ```

**Build Command:** (same as above – builds exe and installer)
- ```powershell
  .\scripts\build_windows.ps1
  ```

**Exact README Path:** /Users/joe/Forge/README.md
