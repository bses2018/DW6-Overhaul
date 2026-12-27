// SPDX-License-Identifier: GPL-2.0-or-later
// Dear ImGui's asserts go to the launcher's log: a message box would stop the runs without a window.
#pragma once
void LogAssert(const char* what, const char* file, int line);
#define IM_ASSERT(_EXPR) ((_EXPR) ? (void)0 : LogAssert(#_EXPR, __FILE__, __LINE__))
