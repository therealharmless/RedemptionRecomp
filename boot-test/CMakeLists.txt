# RedemptionRecomp - ReXGlue Recompiled Project
#
# The SDK package provides rexglue_project and the rexglue_setup_* functions.

cmake_minimum_required(VERSION 3.25)
project(RedemptionRecomp LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if (REXSDK_DIR)
  add_subdirectory("${REXSDK_DIR}" rexglue-sdk)
else ()
  find_package(rexglue 0.16.1 REQUIRED CONFIG)
endif ()
rexglue_project(RedemptionRecomp OUTPUT_DIR generated/default)

# Host sources. src/main.cpp stays on the executable.
set(REDEMPTIONRECOMP_HOST_SOURCES
  src/RedemptionRecomp_hooks.cpp
  src/mod_natives.cpp
  src/mod_menu.cpp
)

# OBJECT and never STATIC, an archive drops the REX_EXPORT symbols.
add_library(RedemptionRecomp_common OBJECT ${REDEMPTIONRECOMP_HOST_SOURCES})
rexglue_setup_host_library(RedemptionRecomp_common)

if (WIN32)
  add_executable(RedemptionRecomp WIN32 src/main.cpp)
else ()
  add_executable(RedemptionRecomp src/main.cpp)
endif ()

rexglue_setup_target(RedemptionRecomp)
target_link_libraries(RedemptionRecomp PRIVATE RedemptionRecomp_common)
