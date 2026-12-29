# Put the portable RedemptionRecomp tools on PATH for this Git Bash shell.
# Use: source RDR1Recomp/tools/env.sh

_TOOLS_WIN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -W)"
_TOOLS_UNIX="$(cygpath -u "$_TOOLS_WIN")"
export PATH="$_TOOLS_UNIX/llvm/bin:$_TOOLS_UNIX/ninja:$_TOOLS_UNIX/rexglue-sdk/win-amd64/bin:$PATH"
export CMAKE_PREFIX_PATH="$_TOOLS_WIN/rexglue-sdk/win-amd64;${CMAKE_PREFIX_PATH:-}"
echo "RedemptionRecomp tools are on PATH for this shell."
