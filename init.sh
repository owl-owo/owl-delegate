#!/bin/sh
# Run with sh, either from the installed Skill or from stdin.
fail() {
    printf 'owl-delegate: %s\n' "$*" >&2
    exit 1
}

is_skill() {
    [ -f "$1/SKILL.md" ] && [ -f "$1/scripts/owl_delegate.py" ] &&
        [ -f "$1/scripts/discovery.py" ] && [ -f "$1/scripts/routes.py" ] &&
        [ -f "$1/scripts/runners.py" ]
}

find_skill() {
    # A local invocation selects that copy. A pipe never searches the working directory.
    case $0 in
        init.sh|*/init.sh)
            root=$(CDPATH='' cd -P "$(dirname "$0")" && pwd -P) || return 1
            if is_skill "$root"; then
                printf '%s\n' "$root"
                return
            fi
            ;;
    esac
    for root in \
        "$HOME/.cc-switch/skills/owl-delegate" \
        "$HOME/.agents/skills/owl-delegate" \
        "$HOME/.claude/skills/owl-delegate" \
        "$HOME/.codex/skills/owl-delegate" \
        "$HOME/.gemini/config/skills/owl-delegate" \
        "$HOME/.gemini/antigravity/skills/owl-delegate" \
        "${XDG_DATA_HOME:-$HOME/.local/share}/owl-delegate" \
        "$HOME/.local/share/owl-delegate" \
        "$HOME/.owl-delegate"
    do
        case $root in /*) ;; *) continue ;; esac
        if is_skill "$root"; then
            printf '%s\n' "$root"
            return
        fi
    done
    return 1
}

configure_path() {
    case :$PATH: in *:"$bin":*) return ;; esac
    case ${SHELL:-} in
        */zsh) profile=${ZDOTDIR:-$HOME}/.zshrc ;;
        */bash)
            profile=$HOME/.bashrc
            # macOS Terminal normally starts Bash as a login shell.
            if [ "$(uname -s)" = Darwin ]; then
                for profile in "$HOME/.bash_profile" "$HOME/.bash_login" "$HOME/.profile"; do
                    [ ! -e "$profile" ] || break
                done
            fi
            ;;
        *) profile='' ;;
    esac
    line='case ":$PATH:" in *:"$HOME/.local/bin":*) ;; *) export PATH="$PATH:$HOME/.local/bin" ;; esac # owl-delegate'
    case $profile in /*) ;; *) profile='' ;; esac
    if [ -e "$profile" ] && { [ ! -f "$profile" ] || [ ! -r "$profile" ] || [ ! -w "$profile" ]; }; then
        profile=''
    fi
    if [ -z "$profile" ] || [ -L "$profile" ]; then
        printf 'Add %s to PATH or use %s directly.\n' "$bin" "$link" >&2
        return
    fi
    if ! grep -Fqx "$line" "$profile" 2>/dev/null; then
        printf '\n%s\n' "$line" >> "$profile"
    fi
    printf 'PATH configured in %s. Open a new terminal.\n' "$profile" >&2
}

main() (
    set -eu
    case ${HOME:-} in /*) ;; *) fail 'HOME must be an absolute path' ;; esac
    root=$(find_skill) || fail 'Skill not found. Install owl-delegate or run sh /path/to/owl-delegate/init.sh'
    python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 9))' ||
        fail 'Python 3.9+ is required'

    entry=$root/scripts/owl_delegate.py
    expected="owl-delegate 0.1.0"  # x-release-please-version
    installed=$(python3 -B "$entry" --version 2>/dev/null) || {
        metadata=$(grep -m 1 '^version = ' "$root/pyproject.toml" 2>/dev/null || true)
        installed="legacy or unreadable Skill ${metadata:-without version metadata}"
    }
    if [ "$installed" != "$expected" ]; then
        fail "Found $installed at $root. Expected $expected. Update the Skill in CC Switch or your installer, then rerun init.sh."
    fi
    bin=$HOME/.local/bin
    link=$bin/owl-delegate
    if [ -L "$link" ] || [ -e "$link" ]; then
        [ -L "$link" ] && [ "$link" -ef "$entry" ] || fail "Refusing to replace $link"
    fi
    current=$(command -v owl-delegate || true)
    [ -z "$current" ] || [ "$current" -ef "$entry" ] || fail "Different owl-delegate on PATH: $current"

    # Some Skill archives lose the executable bit.
    [ -x "$entry" ] || chmod u+x "$entry"
    mkdir -p "$bin"
    [ -L "$link" ] || ln -s "$entry" "$link"
    printf 'Using %s at %s\n' "$installed" "$entry" >&2
    "$link" init
    configure_path
)

main
