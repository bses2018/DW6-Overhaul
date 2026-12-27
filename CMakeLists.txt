cmake_minimum_required(VERSION 3.24)
project(DW6Overhaul LANGUAGES C CXX)

# DW6_WIN.exe is a 32-bit process: everything here must be built for Win32.
if(NOT CMAKE_SIZEOF_VOID_P EQUAL 4)
  message(FATAL_ERROR "Configure with a 32-bit toolchain, e.g. cmake --preset x86-release")
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")  # static CRT: no redist needed

# Keep the build machine's folders out of the binaries: __FILE__ (SDL3 asserts) becomes a path relative to
# the source or build folder (MSVC /d1trimfile, honoured by cl.exe since VS 2019).
if(MSVC)
  file(TO_NATIVE_PATH "${CMAKE_BINARY_DIR}/" _dw6_bin)
  file(TO_NATIVE_PATH "${CMAKE_SOURCE_DIR}/" _dw6_src)
  add_compile_options("/d1trimfile:${_dw6_bin}" "/d1trimfile:${_dw6_src}")
endif()

include(FetchContent)
set(FETCHCONTENT_QUIET OFF)

FetchContent_Declare(minhook
  GIT_REPOSITORY https://github.com/TsudaKageyu/minhook.git
  GIT_TAG v1.3.4
  GIT_SHALLOW TRUE)

set(SDL_SHARED OFF CACHE BOOL "" FORCE)
set(SDL_STATIC ON CACHE BOOL "" FORCE)
set(SDL_TEST_LIBRARY OFF CACHE BOOL "" FORCE)
set(SDL_EXAMPLES OFF CACHE BOOL "" FORCE)
set(SDL_RENDER OFF CACHE BOOL "" FORCE)
set(SDL_GPU OFF CACHE BOOL "" FORCE)
set(SDL_CAMERA OFF CACHE BOOL "" FORCE)
set(SDL_AUDIO OFF CACHE BOOL "" FORCE)
set(SDL_VIDEO ON CACHE BOOL "" FORCE)  # SDL3 gamepad subsystem needs video's event plumbing
FetchContent_Declare(SDL3
  GIT_REPOSITORY https://github.com/libsdl-org/SDL.git
  GIT_TAG release-3.4.22
  GIT_SHALLOW TRUE)

FetchContent_Declare(imgui
  GIT_REPOSITORY https://github.com/ocornut/imgui.git
  GIT_TAG v1.93.1
  GIT_SHALLOW TRUE)

FetchContent_MakeAvailable(minhook SDL3 imgui)

# Dear ImGui has no CMake build; compile the core + Win32/DX9 backends here.
add_library(imgui STATIC
  ${imgui_SOURCE_DIR}/imgui.cpp
  ${imgui_SOURCE_DIR}/imgui_draw.cpp
  ${imgui_SOURCE_DIR}/imgui_tables.cpp
  ${imgui_SOURCE_DIR}/imgui_widgets.cpp
  ${imgui_SOURCE_DIR}/backends/imgui_impl_dx9.cpp
  ${imgui_SOURCE_DIR}/backends/imgui_impl_win32.cpp)
target_include_directories(imgui PUBLIC ${imgui_SOURCE_DIR} ${imgui_SOURCE_DIR}/backends)
target_compile_definitions(imgui PUBLIC IMGUI_DISABLE_OBSOLETE_FUNCTIONS)
# The overlay feeds the pads itself (SDL, overlay.cpp PollPads): the Win32 backend's own XInput
# polling would add X/Y/L1/R1 (ImGui's windowing and tweak keys) and the bridged pad twice.
target_compile_definitions(imgui PRIVATE IMGUI_IMPL_WIN32_DISABLE_GAMEPAD)

add_subdirectory(src)

# Host tests of pure logic shared with the DLL (no game memory).
add_executable(sel_wheel_test tests/sel_wheel_test.cpp)
target_include_directories(sel_wheel_test PRIVATE ${CMAKE_SOURCE_DIR}/src)
add_executable(texture_replace_test tests/texture_replace_test.cpp)
target_include_directories(texture_replace_test PRIVATE ${CMAKE_SOURCE_DIR}/src)
target_compile_options(texture_replace_test PRIVATE /W4 /permissive- /utf-8)
target_compile_definitions(texture_replace_test PRIVATE _CRT_SECURE_NO_WARNINGS)
# Needs a Direct3D 9 graphics card. Built after the DLL, which compiles the shader headers.
add_executable(scene_msaa_test tests/scene_msaa_test.cpp)
add_dependencies(scene_msaa_test dw6overhaul)
target_include_directories(scene_msaa_test PRIVATE ${CMAKE_SOURCE_DIR}/src ${CMAKE_BINARY_DIR}/src/shaders)
target_compile_options(scene_msaa_test PRIVATE /W4 /permissive- /utf-8)
target_compile_definitions(scene_msaa_test PRIVATE _CRT_SECURE_NO_WARNINGS NOMINMAX)
target_link_libraries(scene_msaa_test PRIVATE d3d9 dxgi user32)
target_link_options(scene_msaa_test PRIVATE /LARGEADDRESSAWARE)
# post_aa.cpp and the scene MSAA core together, over several battles. Needs a Direct3D 9 graphics card.
add_executable(post_aa_test tests/post_aa_test.cpp)
add_dependencies(post_aa_test dw6overhaul)
target_include_directories(post_aa_test PRIVATE ${CMAKE_SOURCE_DIR}/src ${CMAKE_SOURCE_DIR}/include
  ${CMAKE_BINARY_DIR}/src/shaders)
target_compile_options(post_aa_test PRIVATE /W4 /permissive- /utf-8)
target_compile_definitions(post_aa_test PRIVATE _CRT_SECURE_NO_WARNINGS NOMINMAX WIN32_LEAN_AND_MEAN)
target_link_libraries(post_aa_test PRIVATE d3d9 user32)
target_link_options(post_aa_test PRIVATE /LARGEADDRESSAWARE)

# MP4 movie player test: decodes, times and draws a clip outside the game (tests/movie_player_test.cpp).
add_executable(movie_player_test tests/movie_player_test.cpp
  src/video/movie_player.cpp src/video/movie_surface.cpp src/video/movie_shell.cpp)
add_dependencies(movie_player_test dw6overhaul)  # its build makes the shader headers
target_include_directories(movie_player_test PRIVATE ${CMAKE_SOURCE_DIR}/src ${CMAKE_BINARY_DIR}/src/shaders)
target_compile_definitions(movie_player_test PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX _CRT_SECURE_NO_WARNINGS)
target_compile_options(movie_player_test PRIVATE /W4 /permissive- /utf-8)
target_link_libraries(movie_player_test PRIVATE d3d9 ole32 mfuuid strmiids user32)
target_link_options(movie_player_test PRIVATE /LARGEADDRESSAWARE)

# The overhaul menu, offline: no window, no graphics card, no game. Also draws its pages to PNG.
add_executable(menu_test tests/menu_test.cpp src/gfx/menu_items.cpp src/gfx/menu_draw.cpp src/core/config.cpp src/game/challenges.cpp)
target_include_directories(menu_test PRIVATE ${CMAKE_SOURCE_DIR}/src ${CMAKE_SOURCE_DIR}/include)
target_compile_definitions(menu_test PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX _CRT_SECURE_NO_WARNINGS)
target_compile_options(menu_test PRIVATE /W4 /permissive- /utf-8)
target_link_libraries(menu_test PRIVATE imgui windowscodecs ole32 user32)
# The same through Direct3D 9, on a small hidden device: needs a graphics card.
add_executable(menu_device_test tests/menu_test.cpp src/gfx/menu_items.cpp src/gfx/menu_draw.cpp src/core/config.cpp src/game/challenges.cpp)
target_include_directories(menu_device_test PRIVATE ${CMAKE_SOURCE_DIR}/src ${CMAKE_SOURCE_DIR}/include)
target_compile_definitions(menu_device_test PRIVATE MENU_TEST_DEVICE WIN32_LEAN_AND_MEAN NOMINMAX _CRT_SECURE_NO_WARNINGS)
target_compile_options(menu_device_test PRIVATE /W4 /permissive- /utf-8)
target_link_libraries(menu_device_test PRIVATE imgui d3d9 windowscodecs ole32 user32)

# "Restart the game" of the menu: run it twice, the second run says how the first one went.
add_executable(restart_test tests/restart_test.cpp src/core/restart.cpp)
target_include_directories(restart_test PRIVATE ${CMAKE_SOURCE_DIR}/src ${CMAKE_SOURCE_DIR}/include)
target_compile_definitions(restart_test PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX _CRT_SECURE_NO_WARNINGS)
target_compile_options(restart_test PRIVATE /W4 /permissive- /utf-8)
target_link_libraries(restart_test PRIVATE user32)

# Texture-upscale pipeline tool (tools/upscale): DXT codec, PNG via WIC, resampling. Host tool, not
# part of the DLL. Large address aware: an x4 upscaler output of a 2048 texture is 8192^2 RGBA.
add_executable(dw6tex tools/upscale/dw6tex.cpp)
target_compile_definitions(dw6tex PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX _CRT_SECURE_NO_WARNINGS)
target_compile_options(dw6tex PRIVATE /W4 /permissive- /utf-8)
target_link_libraries(dw6tex PRIVATE windowscodecs ole32)
target_link_options(dw6tex PRIVATE /LARGEADDRESSAWARE)
