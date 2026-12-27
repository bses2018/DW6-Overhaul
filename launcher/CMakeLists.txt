# SPDX-License-Identifier: GPL-2.0-or-later
# The launcher is a program of its own (64-bit), apart from the 32-bit DLL: configure this folder, not the one above.
#   cmake -S launcher -B <build folder> -A x64
#   cmake --build <build folder> --config Release
# -DFETCHCONTENT_SOURCE_DIR_IMGUI=<folder> takes Dear ImGui from there instead of downloading it.
cmake_minimum_required(VERSION 3.24)
project(DW6Launcher LANGUAGES CXX RC)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")  # nothing to install next to it

include(FetchContent)
# The release has the source of Dear ImGui in it (tools/release/make_release.py): then nothing is downloaded.
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/imgui/imgui.cpp" AND NOT FETCHCONTENT_SOURCE_DIR_IMGUI)
  set(FETCHCONTENT_SOURCE_DIR_IMGUI "${CMAKE_CURRENT_SOURCE_DIR}/imgui")
endif()
FetchContent_Declare(imgui
  GIT_REPOSITORY https://github.com/ocornut/imgui.git
  GIT_TAG v1.93.1   # the version of the in-game menu
  GIT_SHALLOW TRUE)
FetchContent_MakeAvailable(imgui)

add_executable(DW6Launcher WIN32
  src/main.cpp src/app.cpp src/pages.cpp src/core.cpp src/look.cpp src/save_edit.cpp src/ps2_card.cpp src/launcher.rc ../tools/upscale/dw6tex.cpp
  ${imgui_SOURCE_DIR}/imgui.cpp ${imgui_SOURCE_DIR}/imgui_draw.cpp ${imgui_SOURCE_DIR}/imgui_tables.cpp
  ${imgui_SOURCE_DIR}/imgui_widgets.cpp ${imgui_SOURCE_DIR}/backends/imgui_impl_win32.cpp
  ${imgui_SOURCE_DIR}/backends/imgui_impl_dx11.cpp)
target_include_directories(DW6Launcher PRIVATE src ${imgui_SOURCE_DIR} ${imgui_SOURCE_DIR}/backends)
target_compile_definitions(DW6Launcher PRIVATE UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN _CRT_SECURE_NO_WARNINGS
  IMGUI_DISABLE_OBSOLETE_FUNCTIONS IMGUI_USER_CONFIG="imgui_setup.h")
target_link_libraries(DW6Launcher PRIVATE d3d11 dxgi dwmapi d3dcompiler windowscodecs ole32 shell32 user32 gdi32 uuid advapi32)
if(MSVC)
  # The manifest is in launcher.rc. No folder of the build machine in the program.
  target_link_options(DW6Launcher PRIVATE /MANIFEST:NO)
  target_compile_options(DW6Launcher PRIVATE /utf-8 /permissive- "/d1trimfile:${CMAKE_SOURCE_DIR}/" "/d1trimfile:${CMAKE_BINARY_DIR}/" "/d1trimfile:${imgui_SOURCE_DIR}/")
  set_source_files_properties(../tools/upscale/dw6tex.cpp PROPERTIES COMPILE_DEFINITIONS "DW6TEX_BUILT_IN" COMPILE_OPTIONS "/W4")
  set_source_files_properties(src/main.cpp src/app.cpp src/pages.cpp src/core.cpp src/look.cpp src/save_edit.cpp src/ps2_card.cpp PROPERTIES COMPILE_OPTIONS "/W4")
endif()
