# Run from the extracted project root with Git and GitHub CLI installed.
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
if (Test-Path -LiteralPath .git) { throw "This helper is for a new checkout only. Use your existing Git remote." }
if (-not (Test-Path -LiteralPath render.yaml)) { throw "Missing render.yaml" }
Get-Command git,gh | Out-Null
gh auth status
if ($LASTEXITCODE -ne 0) { gh auth login --web --git-protocol https }
if ($LASTEXITCODE -ne 0) { throw "GitHub sign-in did not complete" }
git init -b main
if ($LASTEXITCODE -ne 0) { throw "Git initialization failed" }
git add -- .dockerignore .env.example .gitattributes .github .gitignore backend frontend monitoring nginx scripts seed simulator tests load-tests verification alembic.ini docker-compose.yml pyproject.toml render.yaml README.md ARCHITECTURE.md SETUP.md REPAIR.md docs
if ($LASTEXITCODE -ne 0) { throw "Could not stage the source files" }
git commit -m "Build DeliveryMesh AI ordering and logistics demo"
if ($LASTEXITCODE -ne 0) { throw "Check your Git author configuration, then commit and push manually" }
gh repo create deliverymesh-ai --private --source=. --remote=origin --push
if ($LASTEXITCODE -ne 0) { throw "GitHub did not complete the push. Check for an existing repository." }
Start-Process "https://dashboard.render.com/blueprints"
