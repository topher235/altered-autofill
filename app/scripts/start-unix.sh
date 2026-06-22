#!/usr/bin/env bash
set -Eeuo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENDOR_DIR="$APP_DIR/vendor"
USER_DIR="$(cd "$APP_DIR/.." && pwd)"
PORT="${ALTERED_PROXIES_PORT:-1111}"
PYTHON_VERSION="${ALTERED_PROXIES_PYTHON:-3.13}"
UV_DIR="$APP_DIR/.uv-bin"
UV_BIN="$UV_DIR/uv"

ALTERED_DB_URL="https://github.com/PolluxTroy0/Altered-TCG-Card-Database.git"
ALTERED_DB_BRANCH="main"
MPC_AUTOFILL_URL="https://github.com/chilli-axe/mpc-autofill.git"
MPC_AUTOFILL_BRANCH="master"

cd "$APP_DIR"

step() {
  printf '\n==> %s\n' "$1"
}

fail() {
  printf '\nSetup stopped: %s\n' "$1" >&2
  printf 'Press Enter to close this window.\n' >&2
  read -r _ || true
  exit 1
}

download_file() {
  local url="$1"
  local output="$2"

  if command -v curl >/dev/null 2>&1; then
    curl -LfsS "$url" -o "$output"
  elif command -v wget >/dev/null 2>&1; then
    wget -q "$url" -O "$output"
  else
    fail "curl or wget is required to download setup files."
  fi
}

extract_zip() {
  local archive="$1"
  local destination="$2"

  if command -v unzip >/dev/null 2>&1; then
    unzip -q "$archive" -d "$destination"
  elif command -v ditto >/dev/null 2>&1; then
    mkdir -p "$destination"
    ditto -x -k "$archive" "$destination"
  else
    fail "unzip or ditto is required to extract downloaded repositories."
  fi
}

ensure_uv() {
  if command -v uv >/dev/null 2>&1; then
    UV_BIN="$(command -v uv)"
    printf 'Using uv at %s\n' "$UV_BIN"
    return
  fi

  if [ -x "$UV_BIN" ]; then
    printf 'Using local uv at %s\n' "$UV_BIN"
    return
  fi

  step "Installing uv"
  mkdir -p "$UV_DIR"

  if command -v curl >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$UV_DIR" sh
  elif command -v wget >/dev/null 2>&1; then
    wget -qO- https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$UV_DIR" sh
  else
    fail "curl or wget is required to install uv."
  fi

  [ -x "$UV_BIN" ] || fail "uv was not installed at $UV_BIN."
}

ensure_external_repo() {
  local directory="$1"
  local repo_url="$2"
  local branch="$3"
  local archive_url="${repo_url%.git}/archive/refs/heads/${branch}.zip"
  local label
  label="$(basename "$directory")"

  if [ -d "$directory/.git" ]; then
    if [ "${ALTERED_PROXIES_UPDATE_REPOS:-0}" = "1" ] && command -v git >/dev/null 2>&1; then
      step "Updating $label"
      git -C "$directory" pull --ff-only
    else
      step "$label already exists"
      printf 'Using the existing checkout.\n'
    fi
    return
  fi

  if [ -d "$directory" ] && [ -n "$(find "$directory" -mindepth 1 -maxdepth 1 -print -quit)" ]; then
    step "$label already exists"
    printf 'Using the existing folder.\n'
    return
  fi

  if command -v git >/dev/null 2>&1; then
    step "Cloning $label"
    git clone --depth 1 --branch "$branch" "$repo_url" "$directory"
    return
  fi

  step "Downloading $label"
  local tmp_dir
  tmp_dir="$(mktemp -d)"

  download_file "$archive_url" "$tmp_dir/repo.zip"
  extract_zip "$tmp_dir/repo.zip" "$tmp_dir"

  local extracted_dir
  extracted_dir="$(find "$tmp_dir" -mindepth 1 -maxdepth 1 -type d -print -quit)"
  [ -n "$extracted_dir" ] || fail "Downloaded archive for $label did not contain a folder."

  rm -rf "$directory"
  mv "$extracted_dir" "$directory"
  rm -rf "$tmp_dir"
}

url_ready() {
  local url="$1"

  if command -v curl >/dev/null 2>&1; then
    curl -fsS "$url" >/dev/null 2>&1
  elif command -v wget >/dev/null 2>&1; then
    wget -q --spider "$url" >/dev/null 2>&1
  else
    return 1
  fi
}

open_url() {
  local url="$1"

  if command -v open >/dev/null 2>&1; then
    open "$url" >/dev/null 2>&1 || true
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$url" >/dev/null 2>&1 || true
  else
    printf 'Open this address in your browser: %s\n' "$url"
  fi
}

open_when_ready() {
  local url="http://127.0.0.1:${PORT}/"
  local ready_url="http://127.0.0.1:${PORT}/api/filters"

  for _ in $(seq 1 60); do
    if url_ready "$ready_url"; then
      open_url "$url"
      return
    fi
    sleep 1
  done

  printf 'The browser did not open automatically. Try %s\n' "$url"
}

step "Preparing Altered Proxy Browser"
mkdir -p "$VENDOR_DIR" "$USER_DIR/output/print"
ensure_uv
ensure_external_repo "$VENDOR_DIR/Altered-TCG-Card-Database" "$ALTERED_DB_URL" "$ALTERED_DB_BRANCH"
ensure_external_repo "$VENDOR_DIR/mpc-autofill" "$MPC_AUTOFILL_URL" "$MPC_AUTOFILL_BRANCH"

step "Installing Python and app dependencies"
"$UV_BIN" sync --python "$PYTHON_VERSION"

if url_ready "http://127.0.0.1:${PORT}/api/filters"; then
  step "Altered Proxy Browser is already running"
  open_url "http://127.0.0.1:${PORT}/"
  exit 0
fi

step "Starting Altered Proxy Browser"
printf 'When the browser opens, keep this window open while using the app.\n'
printf 'Local address: http://127.0.0.1:%s/\n' "$PORT"

open_when_ready &
cd "$APP_DIR/card-browser"
exec "$UV_BIN" run --project "$APP_DIR" python -m uvicorn app:app --host 127.0.0.1 --port "$PORT"
