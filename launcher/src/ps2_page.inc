// SPDX-License-Identifier: GPL-2.0-or-later
// Progress from the PlayStation 2, as a page. Part of pages.cpp, inside its namespace. What is found in the file is in
// ps2_card.cpp, what becomes of it in save_ps2.inc.

struct FromPs2 {
  std::string path, stamp, message;  // stamp: the saves the plan was made for
  ps2_card::Result found;
  int which = 0, planned = -1;
  save_edit::Ps2Plan plan;
  bool good = true;
} g_ps2;

std::string Count(int n, const char* one, const char* many) { return std::to_string(n) + " " + (n == 1 ? one : many); }

void Ps2Page(Pen p) {
  FromPs2& s = g_ps2;
  if (!g_edit.read || (!ImGui::IsAnyMouseDown() && ImGui::GetTime() - g_edit.checked > 1)) ReadEditor();
  Words(p, "Did you play Dynasty Warriors 6 on the PlayStation 2? Bring your officers, weapons, horses and stories over and go on from there. It works with the American game and with Shin Sangoku Musou 5 Special from Japan.");
  p.y += Px(10);
  Notice(p, s.message, s.good);
  const std::string choose = s.path.empty() ? "Choose the file ..." : "Another file ...";
  const float w = ButtonWidth(choose);
  const float y = Row(p, "Your PS2 save", s.path.empty() ? "The memory card of PCSX2 (.ps2), or a single save (.psu, .psv). It is only read, never changed." : s.path, "", !s.path.empty());
  if (Button("ps2.choose", p.Right() - Px(10) - w, y - Px(15), w, choose, true, s.path.empty())) {
    if (const std::string path = Pick("Your PS2 memory card, or a save from it", false, L"*.ps2;*.psu;*.psv;*.bin;*.mc2;*.mcd;*.sps;*.xps;*.max;*.cbs"); !path.empty()) {
      s = {};
      s.path = path, s.found = ps2_card::Open(TextPath(path));
      AddLog("PS2 save: " + std::to_string(s.found.saves.size()) + " found. " + s.found.problem);
    }
  }
  if (!s.found.problem.empty()) Notice(p, s.found.problem);
  if (!g_edit.set.problem.empty()) Notice(p, g_edit.set.problem);
  if (!s.found.saves.empty() && g_edit.set.problem.empty()) {
    std::vector<std::string> names;
    for (const ps2_card::Found& f : s.found.saves) names.push_back(std::string(f.japanese ? "Shin Sangoku Musou 5 Special" : "Dynasty Warriors 6") + (f.when.empty() ? "" : ", " + f.when));
    if (names.size() > 1) {
      for (size_t i = 0; i < names.size(); ++i) {
        const float line = Row(p, names[i], "", "", true);
        if (const int n = Choices("ps2.which" + std::to_string(i), p.Right() - Px(120), p.Right() - Px(10), line, {"Use this"}, s.which == int(i) ? 0 : -1, true); n == 0) s.which = int(i);
      }
    }
    if (s.planned != s.which || s.stamp != g_edit.saves_stamp) {
      s.plan = save_edit::PlanPs2(g_edit.set, g_edit.game.tree, s.found.saves[size_t(s.which)].bytes);
      s.planned = s.which, s.stamp = g_edit.saves_stamp;
    }
    const save_edit::Ps2Gain& g = s.plan.gain;
    Heading(p, "What comes over", names[size_t(s.which)]);
    if (!s.plan.problem.empty()) {
      Notice(p, s.plan.problem);
    } else {
      const bool any = s.plan.after.file != g_edit.set.file;
      const auto line = [&](bool there, const std::string& text) {
        if (!there) return;
        DrawTick(ImVec2(p.x + Px(14), p.y + Px(10)), Px(7), 0, false);
        Text(Body(15), p.x + Px(34), p.y + Px(10), text, Plain(kWhite));
        p.y += Px(26);
      };
      line(g.levels > 0, Count(g.levels, "officer reaches a higher level", "officers reach a higher level"));
      line(g.unlocked > 0, Count(g.unlocked, "officer is unlocked", "officers are unlocked"));
      line(g.weapons > 0, Count(g.weapons, "weapon", "weapons"));
      line(g.horses > 0, Count(g.horses, "horse", "horses"));
      line(g.stories > 0, Count(g.stories, "finished story", "finished stories"));
      line(g.battles > 0, Count(g.battles, "won battle", "won battles"));
      line(g.records, "The better scores, times and K.O.s");
      if (!any) Words(p, g.weapons_left || g.horses_left || g.busy || g.extra_left ? "Nothing more for now: everything else from this save is already here." : "Nothing new: your save here already has everything from this one.");
      p.y += Px(8);
      const auto left = [&](bool there, const std::string& text) {
        if (there) Words(p, text, kAlert), p.y += Px(6);
      };
      left(g.weapons_left > 0, Count(g.weapons_left, "weapon finds", "weapons find") + " no room, because an officer carries eight. Remove some in the save editor, then do this again.");
      left(g.horses_left > 0, Count(g.horses_left, "horse finds", "horses find") + " no room, because the stable has eight places.");
      left(g.busy > 0, Count(g.busy, "officer is", "officers are") + " left out: they are in the middle of a battle that you saved here. Finish it in the game, then do this again.");
      left(g.extra_left, "Your progress in the stories that only the PS2 has is left out. Install the PS2 stories on the Content page, start the game once and save, then do this again.");
      p.y += Px(4);
      if (app.running) Notice(p, "The game is running. Close it first.");
      if (Button("ps2.bring", p.x, p.y, ButtonWidth("Bring it over"), "Bring it over", any && !app.running, true) && (!app.still || app.may_write)) {
        const save_edit::Outcome done = save_edit::BringPs2(app.folders, g_edit.set, g_edit.game.tree, s.found.saves[size_t(s.which)].bytes, [] { return !app.game_closed && ProcessRunning(L"DW6_WIN.exe"); });
        s.good = done.ok, s.message = done.ok ? "Done. Go on where you left off. " + done.message : done.message;
        AddLog("PS2 save: " + done.message);
        g_edit.saves_stamp.clear(), ReadEditor();
        RefreshSaves();
        ImGui::SetScrollY(0);
      }
      p.y += Px(46);
    }
  }
  Heading(p, "Good to know");
  for (const char* text : {"Nothing you have here gets lost. For each officer the higher level counts, and weapons and horses are added to yours.",
                           "All your save files are copied first. The copy is in the list under Backups.",
                           "Not brought over: a story you are in the middle of, a battle you saved half-way, and the ranking.",
                           "On a real PS2, copy the save to a USB stick first, for example with uLaunchELF. Packed saves (.max, .cbs) have to go onto a PCSX2 memory card first."}) {
    Glow(ImVec2(p.x + Px(8), p.y + Px(10)), Px(5), Px(5), Rgb(kChosen));
    Pen line_pen{p.x + Px(24), p.y, p.w - Px(24)};
    Words(line_pen, text);
    p.y = line_pen.y + Px(8);
  }
  ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + Px(8)));
  ImGui::Dummy(ImVec2(1, 1));
}
