#!/usr/bin/env bash
# Fails if tracked files look like they leak secrets or personal data.
set -u
fail=0

bad=$(git ls-files | grep -E '(^|/)\.env($|\.)|\.db($|-)|^deploy/|^backups/|^data/|config\.local\.toml|docker-compose\.override\.yml$' | grep -v -E '\.env\.example$|override\.example\.yml$')
if [ -n "$bad" ]; then echo "Private files tracked:"; echo "$bad"; fail=1; fi

# token-like strings (long base64url run) assigned to secret-ish names
pattern='(TOKEN|SECRET|PASSWORD|API_KEY)[A-Z_]*[=:] *.?[A-Za-z0-9_-]{32,}'
hits=$(git ls-files -z | xargs -0 grep -nIE "$pattern" 2>/dev/null | grep -v 'check_public.sh')
if [ -n "$hits" ]; then echo "Token-like strings:"; echo "$hits"; fail=1; fi

# optional personal denylist (gitignored): one regex per line
if [ -f deploy/denylist.txt ]; then
  h=$(git ls-files -z | xargs -0 grep -nIEf deploy/denylist.txt 2>/dev/null)
  if [ -n "$h" ]; then echo "Denylist matches:"; echo "$h"; fail=1; fi
fi

[ $fail -eq 0 ] && echo "check-public: ok"
exit $fail
