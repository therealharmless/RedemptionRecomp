@echo off
rem Put the portable RedemptionRecomp tools on PATH for this Command Prompt window.
rem Use: call RDR1Recomp\tools\env.cmd
set "RC_TOOLS=%~dp0"
set "PATH=%RC_TOOLS%llvm\bin;%RC_TOOLS%ninja;%RC_TOOLS%rexglue-sdk\win-amd64\bin;%PATH%"
set "CMAKE_PREFIX_PATH=%RC_TOOLS%rexglue-sdk\win-amd64;%CMAKE_PREFIX_PATH%"
echo RedemptionRecomp tools are on PATH for this window.
