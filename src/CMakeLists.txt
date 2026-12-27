# DW6 Overhaul core: ships as dinput8.dll next to DW6_WIN.exe.
# The game imports DINPUT8.dll, so Windows loads this DLL from the game folder
# first; it forwards DirectInput to the system copy and installs every hook.

add_library(dw6overhaul SHARED
  core/dllmain.cpp
  core/log.cpp
  core/pacing.cpp
  core/restart.cpp
  core/crash.cpp
  core/config.cpp
  core/hooks.cpp
  core/settings_api.cpp
  game/loose_files.cpp
  game/movies.cpp
  game/controls.cpp
  game/quality.cpp
  game/shadow_stable.cpp
  game/framerate.cpp
  game/frame_interp.cpp
  game/resolution.cpp
  game/aspect.cpp
  game/roster.cpp
  game/weapon_names.cpp
  game/voice_bank.cpp
  game/unitlist_watch.cpp
  game/ps2content.cpp
  game/ps2maps.cpp
  game/ps2battles.cpp
  game/slot42.cpp
  game/officer_texts.cpp
  game/slot42_content.cpp
  game/slot42_voice.cpp
  game/battle_sound.cpp
  game/battle_memory.cpp
  game/guest_bullets.cpp
  game/movesets.cpp
  game/weapon_kinds.cpp
  game/weapon_models.cpp
  game/ps2hits.cpp
  game/renbu_aura.cpp
  game/renbu_musou.cpp
  game/draw_distance.cpp
  game/engine_fixes.cpp
  game/loading.cpp
  game/feature_tests.cpp
  game/full_stats.cpp
  game/king_horses.cpp
  game/challenges.cpp
  game/music_menu.cpp
  game/mythic_weapons.cpp
  game/extra_outfits.cpp
  game/evolved_aura.cpp
  game/transform_clip.cpp
  gfx/aura_glow.cpp
  game/life_bars.cpp
  game/outfit_diamonds.cpp
  game/test_orochi.cpp
  game/outfit_files.cpp
  gfx/d3d9_hooks.cpp
  gfx/overlay.cpp
  gfx/menu_items.cpp
  gfx/menu_draw.cpp
  gfx/windows_hdr.cpp
  gfx/debug_capture.cpp
  gfx/prompt_glyphs.cpp
  gfx/post_aa.cpp
  gfx/scene_msaa.cpp
  gfx/movie_filter.cpp
  gfx/texture_replace.cpp
  video/movie_player.cpp
  video/movie_surface.cpp
  video/movie_shell.cpp
  input/dinput_proxy.cpp
  input/virtual_pad.cpp
  input/gamepad.cpp
  input/script_input.cpp
  input/xinput_bridge.cpp
  exports.def
)

# Post-AA shaders, compiled with the Windows SDK's fxc into byte-array headers.
file(GLOB FXC_CANDIDATES "C:/Program Files (x86)/Windows Kits/10/bin/10.*/x64")
list(SORT FXC_CANDIDATES ORDER DESCENDING)
find_program(FXC fxc PATHS "$ENV{WindowsSdkVerBinPath}/x64" ${FXC_CANDIDATES} REQUIRED)
set(POST_AA_HLSL ${CMAKE_CURRENT_SOURCE_DIR}/gfx/shaders/post_aa.hlsl)
set(SHADER_OUT ${CMAKE_CURRENT_BINARY_DIR}/shaders)
add_custom_command(
  OUTPUT ${SHADER_OUT}/post_aa_ps.h ${SHADER_OUT}/post_aa_vs.h
  COMMAND ${CMAKE_COMMAND} -E make_directory ${SHADER_OUT}
  COMMAND ${FXC} /nologo /O3 /T ps_3_0 /E PSMain /Vn kPostAaPS /Fh ${SHADER_OUT}/post_aa_ps.h ${POST_AA_HLSL}
  COMMAND ${FXC} /nologo /T vs_3_0 /E VSMain /Vn kPostAaVS /Fh ${SHADER_OUT}/post_aa_vs.h ${POST_AA_HLSL}
  DEPENDS ${POST_AA_HLSL}
  COMMENT "Compiling post-AA shaders")
target_sources(dw6overhaul PRIVATE ${SHADER_OUT}/post_aa_ps.h ${SHADER_OUT}/post_aa_vs.h)
# SMAA 1x (post_aa = 2): three passes, reference SMAA.hlsl (MIT) in shaders/smaa.
set(SMAA_HLSL ${CMAKE_CURRENT_SOURCE_DIR}/gfx/shaders/smaa_passes.hlsl)
set(SMAA_HEADERS)
foreach(pass Edge Blend Neighbor)
  add_custom_command(
    OUTPUT ${SHADER_OUT}/smaa_${pass}_ps.h ${SHADER_OUT}/smaa_${pass}_vs.h
    COMMAND ${CMAKE_COMMAND} -E make_directory ${SHADER_OUT}
    COMMAND ${FXC} /nologo /O3 /T ps_3_0 /E ${pass}PS /Vn kSmaa${pass}PS /Fh ${SHADER_OUT}/smaa_${pass}_ps.h ${SMAA_HLSL}
    COMMAND ${FXC} /nologo /T vs_3_0 /E ${pass}VS /Vn kSmaa${pass}VS /Fh ${SHADER_OUT}/smaa_${pass}_vs.h ${SMAA_HLSL}
    DEPENDS ${SMAA_HLSL} ${CMAKE_CURRENT_SOURCE_DIR}/gfx/shaders/smaa/SMAA.hlsl
    COMMENT "Compiling SMAA ${pass} shaders")
  list(APPEND SMAA_HEADERS ${SHADER_OUT}/smaa_${pass}_ps.h ${SHADER_OUT}/smaa_${pass}_vs.h)
endforeach()
target_sources(dw6overhaul PRIVATE ${SMAA_HEADERS})

# Scene MSAA: the frame copied back into the multisampled target (gfx/scene_msaa_core.h).
set(SCENE_MSAA_HLSL ${CMAKE_CURRENT_SOURCE_DIR}/gfx/shaders/scene_msaa.hlsl)
add_custom_command(
  OUTPUT ${SHADER_OUT}/scene_msaa_ps.h ${SHADER_OUT}/scene_msaa_vs.h
  COMMAND ${CMAKE_COMMAND} -E make_directory ${SHADER_OUT}
  COMMAND ${FXC} /nologo /O3 /T ps_3_0 /E PSMain /Vn kSceneMsaaPS /Fh ${SHADER_OUT}/scene_msaa_ps.h ${SCENE_MSAA_HLSL}
  COMMAND ${FXC} /nologo /T vs_3_0 /E VSMain /Vn kSceneMsaaVS /Fh ${SHADER_OUT}/scene_msaa_vs.h ${SCENE_MSAA_HLSL}
  DEPENDS ${SCENE_MSAA_HLSL}
  COMMENT "Compiling scene MSAA shaders")
target_sources(dw6overhaul PRIVATE ${SHADER_OUT}/scene_msaa_ps.h ${SHADER_OUT}/scene_msaa_vs.h)

# Energy flames of the evolved outfit (gfx/aura_glow_core.h).
set(AURA_GLOW_HLSL ${CMAKE_CURRENT_SOURCE_DIR}/gfx/shaders/aura_glow.hlsl)
set(AURA_GLOW_HEADERS ${SHADER_OUT}/aura_glow_vs.h)
add_custom_command(
  OUTPUT ${SHADER_OUT}/aura_glow_vs.h
  COMMAND ${CMAKE_COMMAND} -E make_directory ${SHADER_OUT}
  COMMAND ${FXC} /nologo /T vs_3_0 /E VSMain /Vn kGlowVS /Fh ${SHADER_OUT}/aura_glow_vs.h ${AURA_GLOW_HLSL}
  DEPENDS ${AURA_GLOW_HLSL}
  COMMENT "Compiling the energy flames' vertex shader")
foreach(pass White Seed Blur Smoke Look Scene Body)
  add_custom_command(
    OUTPUT ${SHADER_OUT}/aura_glow_${pass}_ps.h
    COMMAND ${CMAKE_COMMAND} -E make_directory ${SHADER_OUT}
    COMMAND ${FXC} /nologo /O3 /T ps_3_0 /E ${pass}PS /Vn kGlow${pass}PS /Fh ${SHADER_OUT}/aura_glow_${pass}_ps.h ${AURA_GLOW_HLSL}
    DEPENDS ${AURA_GLOW_HLSL}
    COMMENT "Compiling the energy flames: ${pass}")
  list(APPEND AURA_GLOW_HEADERS ${SHADER_OUT}/aura_glow_${pass}_ps.h)
endforeach()
target_sources(dw6overhaul PRIVATE ${AURA_GLOW_HEADERS})

# FSR 1 movie upscaling shaders (gfx/movie_filter.cpp).
set(MOVIE_FSR_HLSL ${CMAKE_CURRENT_SOURCE_DIR}/gfx/shaders/movie_fsr.hlsl)
add_custom_command(
  OUTPUT ${SHADER_OUT}/movie_fsr_vs.h ${SHADER_OUT}/movie_easu_ps.h ${SHADER_OUT}/movie_rcas_ps.h
  COMMAND ${CMAKE_COMMAND} -E make_directory ${SHADER_OUT}
  COMMAND ${FXC} /nologo /T vs_3_0 /E VSMain /Vn kMovieFsrVS /Fh ${SHADER_OUT}/movie_fsr_vs.h ${MOVIE_FSR_HLSL}
  COMMAND ${FXC} /nologo /O3 /T ps_3_0 /E PSEasu /Vn kMovieEasuPS /Fh ${SHADER_OUT}/movie_easu_ps.h ${MOVIE_FSR_HLSL}
  COMMAND ${FXC} /nologo /O3 /T ps_3_0 /E PSRcas /Vn kMovieRcasPS /Fh ${SHADER_OUT}/movie_rcas_ps.h ${MOVIE_FSR_HLSL}
  DEPENDS ${MOVIE_FSR_HLSL}
  COMMENT "Compiling FSR 1 movie shaders")
target_sources(dw6overhaul PRIVATE ${SHADER_OUT}/movie_fsr_vs.h ${SHADER_OUT}/movie_easu_ps.h ${SHADER_OUT}/movie_rcas_ps.h)

# MP4 movie frames: YUV -> RGB (video/movie_surface.cpp; also used by movie_player_test).
set(MOVIE_YUV_HLSL ${CMAKE_CURRENT_SOURCE_DIR}/gfx/shaders/movie_yuv.hlsl)
add_custom_command(
  OUTPUT ${SHADER_OUT}/movie_yuv_vs.h ${SHADER_OUT}/movie_yuv_ps.h
  COMMAND ${CMAKE_COMMAND} -E make_directory ${SHADER_OUT}
  COMMAND ${FXC} /nologo /T vs_3_0 /E VSMain /Vn kMovieYuvVS /Fh ${SHADER_OUT}/movie_yuv_vs.h ${MOVIE_YUV_HLSL}
  COMMAND ${FXC} /nologo /O3 /T ps_3_0 /E PSMain /Vn kMovieYuvPS /Fh ${SHADER_OUT}/movie_yuv_ps.h ${MOVIE_YUV_HLSL}
  DEPENDS ${MOVIE_YUV_HLSL}
  COMMENT "Compiling MP4 movie shaders")
target_sources(dw6overhaul PRIVATE ${SHADER_OUT}/movie_yuv_vs.h ${SHADER_OUT}/movie_yuv_ps.h)

target_include_directories(dw6overhaul PRIVATE ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_SOURCE_DIR}/include ${SHADER_OUT})
target_compile_definitions(dw6overhaul PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX DIRECTINPUT_VERSION=0x0800 _CRT_SECURE_NO_WARNINGS)
target_compile_options(dw6overhaul PRIVATE /W4 /permissive- /utf-8)
# Mid-function caves in ps2content.cpp do not save xmm registers: keep SSE out
# of that file (see the note above its thunks).
set_source_files_properties(game/ps2content.cpp game/ps2maps.cpp game/ps2battles.cpp game/ps2hits.cpp game/guest_bullets.cpp
  PROPERTIES COMPILE_OPTIONS "/arch:IA32")
target_link_libraries(dw6overhaul PRIVATE minhook imgui SDL3::SDL3-static dxguid shlwapi winmm gdiplus
  mfuuid strmiids ole32)  # interface ids only: Media Foundation itself is loaded at run time (movie_player.cpp)
set_target_properties(dw6overhaul PROPERTIES OUTPUT_NAME dinput8)
