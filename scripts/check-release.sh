#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

version="$(tr -d '[:space:]' < VERSION)"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || {
  echo "Invalid VERSION: $version" >&2
  exit 1
}

plugin_version="$(jq -r '.version // empty' .codex-plugin/plugin.json)"
[[ "$plugin_version" == "$version" ]] || {
  echo "Version mismatch: VERSION=$version plugin=$plugin_version" >&2
  exit 1
}
grep -Fq "## v$version " CHANGELOG.md || {
  echo "CHANGELOG.md has no entry for v$version" >&2
  exit 1
}

# Tooling-only patches leave the TeX packages byte-for-byte unchanged.
theme_version=$(<THEME_VERSION)
[[ "$theme_version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ &&
   "${theme_version%.*}" == "${version%.*}" && ${theme_version##*.} -le ${version##*.} ]] || {
  echo "Incompatible theme version $theme_version for release $version" >&2
  exit 1
}
for theme in themes/*.sty; do
  package=$(basename "$theme" .sty)
  grep -Eq "^\\\\ProvidesPackage\\{$package\\}\\[[0-9/]+ v${theme_version//./[.]}[ ]" "$theme" || {
    echo "Version mismatch in $theme: expected v$theme_version" >&2
    exit 1
  }
done

for template in templates/*.tex; do
  snapshot="skills/vsp-beamer/references/templates/$(basename "$template")"
  cmp -s "$template" "$snapshot" || {
    echo "Template snapshot mismatch: $template" >&2
    exit 1
  }
done

for script in scripts/*.sh scripts/vsp-beamer; do
  bash -n "$script"
done

for forbidden in dist .vspi; do
  [[ ! -e "$forbidden" ]] || {
    echo "Obsolete directory must be removed: $forbidden" >&2
    exit 1
  }
done

if find . -type f -not -path './.git/*' -not -path './build/*' -not -path './.beamer-cache/*' \
    \( -name '*.aux' -o -name '*.fdb_latexmk' -o -name '*.fls' -o -name '*.log' \
       -o -name '*.nav' -o -name '*.out' -o -name '*.snm' -o -name '*.toc' \
       -o -name '*.vrb' -o -name '*.xdv' \) | grep -q .; then
  echo 'Generated LaTeX files found outside build/ or .beamer-cache/.' >&2
  exit 1
fi

printf 'Release metadata v%s passed.\n' "$version"
