// SPDX-License-Identifier: GPL-2.0-or-later
// The page of the save editor. Part of pages.cpp, inside its namespace: it draws with the widgets from there. What may be
// changed, and the writing, is in save_edit.cpp; this only shows it and collects what the player wants.

struct Draft {
  int level = 1;
  std::vector<save_edit::Weapon> weapons;
  int equipped = 0;
};
struct Editor {
  bool read = false;
  double checked = -100;
  std::string saves_stamp, game_stamp;  // what the files looked like when they were read
  save_edit::Set set;
  save_edit::GameFiles game;
  std::array<Draft, save_edit::kOfficers> draft;
  int who = -1;   // the officer on the right, -1: all of them
  int chosen = -1;  // the row of the list of weapons; -1: the one that is carried
  // The weapon that is being changed is a copy: nothing happens to the real one before "Done".
  bool changing = false, cut = false;  // cut: it was stronger than what can be made
  int slot = 0;                        // where it goes; one behind the last: a new one
  save_edit::Weapon work;
  int everyone = 50;
  bool ask = false, good = true;
  std::string message;
  char search[40] = "";
} g_edit;

std::string OfficerName(int o) {
  const auto at = app.officers.find(save_edit::KeyOf(o));
  return at == app.officers.end() ? save_edit::KeyOf(o) : at->second;
}

// Why this officer cannot be changed; empty: they can.
std::string WhyNot(int o) {
  using save_edit::State;
  const save_edit::Officer& now = g_edit.set.officer[size_t(o)];
  if (o >= save_edit::kStock) {
    const Entry* e = FindEntry(save_edit::KeyOf(o));
    if (!e || !e->installed) return "Not installed. Officers are added on the Content page.";
    if (IniValue(e->to) != e->to.on) return "Switched off on the Content page.";
    if (o == save_edit::kStock && now.state == State::kOpen && !now.unlocked && now.level == 1 && !now.experience && IniValue({"Content", "menghuo_unlock_in_battle", "1", "0", "0"}) == "1")
      return "Not unlocked yet. You chose to earn this officer in the Battle of Han Zhong.";
  }
  switch (now.state) {
    case State::kNoRecord: return "Nothing saved yet. Start the game, save once and close it again.";
    case State::kLocked: return "Not unlocked in the game yet.";
    case State::kInBattle: return "In the middle of a battle that you saved. Finish that battle in the game first.";
    case State::kStrange: return "Something in this officer's save is not as expected, so it is left alone.";
    default: break;
  }
  if (!g_edit.game.tree.Has(o)) return g_edit.game.problem.empty() ? "The skill tree of this officer was not found in the game folder." : g_edit.game.problem;
  return {};
}

bool LevelChanged(int o) { return g_edit.draft[size_t(o)].level != g_edit.set.officer[size_t(o)].level; }
bool WeaponsChanged(int o) {
  const Draft& d = g_edit.draft[size_t(o)];
  const save_edit::Officer& now = g_edit.set.officer[size_t(o)];
  return d.weapons != now.weapons || d.equipped != now.equipped;
}
int ChangedOfficers() {
  int n = 0;
  for (int o = 0; o < save_edit::kOfficers; ++o) n += LevelChanged(o) || WeaponsChanged(o);
  return n;
}
void ForgetDrafts() {
  for (size_t o = 0; o < g_edit.draft.size(); ++o) g_edit.draft[o] = {g_edit.set.officer[o].level, g_edit.set.officer[o].weapons, g_edit.set.officer[o].equipped};
  g_edit.chosen = -1, g_edit.changing = false, g_edit.ask = false;
}

void ReadEditor() {
  Editor& e = g_edit;
  e.checked = ImGui::GetTime();
  std::string stamp = PathText(app.folders.saves), game = PathText(GameFolder()) + std::to_string(app.ini.time);
  for (const SaveFile& s : SavesIn(app.folders.saves)) stamp += "|" + std::to_string(s.there) + "," + std::to_string(s.bytes) + "," + std::to_string(s.time);
  if (!e.read || game != e.game_stamp) e.game = save_edit::ReadGame(GameFolder(), app.ini), e.game_stamp = game;
  if (e.read && stamp == e.saves_stamp) return;
  const bool lost = e.read && ChangedOfficers() > 0;
  e.set = save_edit::Read(app.folders.saves), e.saves_stamp = stamp, e.read = true;
  ForgetDrafts();
  if (lost) e.good = false, e.message = "Your saves were changed by something else, so they are shown anew. What you had not saved here is gone.";
}

void SaveDrafts() {
  Editor& e = g_edit;
  std::vector<save_edit::Change> list;
  for (int o = 0; o < save_edit::kOfficers; ++o) {
    if (!LevelChanged(o) && !WeaponsChanged(o)) continue;
    const Draft& d = e.draft[size_t(o)];
    list.push_back({o, LevelChanged(o) ? d.level : 0, WeaponsChanged(o), d.weapons, d.equipped});
  }
  const save_edit::Outcome done = save_edit::Save(app.folders, e.set, e.game.tree, list, [] { return !app.game_closed && ProcessRunning(L"DW6_WIN.exe"); });
  e.good = done.ok, e.message = done.message;
  AddLog("save editor: officers: " + std::to_string(list.size()) + ". " + done.message);
  if (done.ok) ForgetDrafts(), e.saves_stamp.clear(), ReadEditor();
  RefreshSaves();
}

// - and + with the game's row of blocks between them; the blocks can be pulled. The value stands at the right.
bool Bar(const std::string& id, float x0, float x1, float y, int low, int high, int* value, bool enabled) {
  const float b = Px(26), h = Px(28), number = Px(52), from = x0 + b + Px(8), to = x1 - number - b - Px(8);
  int v = *value;
  const auto end = [&](const char* sign, float x, int step) {
    ImGui::PushItemFlag(ImGuiItemFlags_ButtonRepeat, true);
    bool hot;
    const bool may = enabled && (step < 0 ? v > low : v < high);
    if (Hit(id + sign, x, y - h * 0.5f, x + b, y + h * 0.5f, may, &hot)) v += step;
    ImGui::PopItemFlag();
    DrawArrow(ImVec2(x + b * 0.5f, y), Px(12), step > 0, Rgb(hot ? kChosen : kWhite, may ? 1 : 0.25f));
  };
  end("<", x0, -1);
  bool hot;
  Hit(id, from, y - h * 0.5f, to, y + h * 0.5f, enabled, &hot);
  if (enabled && ImGui::IsItemActive() && ImGui::IsMouseDown(0))
    v = low + int(std::lround(std::clamp((ImGui::GetIO().MousePos.x - from) / (to - from), 0.f, 1.f) * float(high - low)));
  end(">", to + Px(8), 1);
  v = std::clamp(v, low, high);
  DrawBlocks(from, y - Px(7), to, y + Px(7), float(v - low) / float(std::max(1, high - low)), !enabled);
  Text(Label(18), x1 - Px(4), y, std::to_string(v), enabled ? Ink{0xFFD37A, 0xFF9A1E, 1, 0, 0, 1, 0.9f} : Plain(kGrey), 1);
  if (v == *value) return false;
  *value = v;
  return true;
}

void DrawLock(ImVec2 c, float size, ImU32 colour) {
  ImDrawList* dl = canvas.dl;
  dl->AddRectFilled(ImVec2(c.x - size * 0.55f, c.y - size * 0.05f), ImVec2(c.x + size * 0.55f, c.y + size * 0.75f), colour, size * 0.1f);
  dl->PathArcTo(ImVec2(c.x, c.y - size * 0.05f), size * 0.36f, 3.14159f, 6.28318f, 16);
  dl->PathStroke(colour, std::max(1.f, size * 0.18f));
}

struct Trait {
  const char *name, *about;
};
constexpr Trait kTraits[save_edit::kAttributes] = {
    {"Air Wave", "Your attacks send out a wave."},
    {"Mystic Seal", "Fire, ice and lightning do more. Needs an element."},
    {"True Musou", "Every Musou is a True Musou."},
    {"Leech", "Hard hits on officers give you back a little life."},
    {"Concentration", "A stronger Musou that uses the gauge up twice as fast."},
    {"Balance", "You win more easily when weapons lock."},
    {"Berserk", "You deal half as much damage again, and take it too."},
    {"Renbu Spirit", "The Renbu gauge holds out twice as long."},
    {"Arrow Sight", "Your attacks knock arrows out of the air."},
    {"Flash", "A small chance to strike down an enemy at once."}};
const std::vector<std::string> kRanks = {"Standard", "Strength", "Skill"}, kElements = {"None", "Fire", "Ice", "Lightning"};
int ElementChoice(uint32_t element) { return element == save_edit::kNoElement ? 0 : int(element) + 1; }

void EditWeapon(Pen& p, int o, save_edit::Weapon& w, bool can) {
  using namespace save_edit;
  int rank = RankOf(o, w);
  const std::string id = "weapon.";
  float y = Row(p, "Kind", "", "", can);
  if (const int n = Choices(id + "kind", p.x + p.w * 0.45f, p.Right() - Px(10), y, kRanks, rank, can); n >= 0) w.row = RowOf(o, n), rank = n, w.bonus = std::min(w.bonus, MostBonus(rank));
  y = Row(p, "Attack", "", "", can);
  int attack = kBaseAttack[rank] + int(w.bonus);
  if (Bar(id + "attack", p.x + p.w * 0.40f, p.Right() - Px(10), y, kBaseAttack[rank], kMostAttack, &attack, can)) w.bonus = uint32_t(attack - kBaseAttack[rank]);
  y = Row(p, "Element", "", "", can);
  if (const int n = Choices(id + "element", p.x + p.w * 0.35f, p.Right() - Px(10), y, kElements, ElementChoice(w.element), can); n >= 0) {
    w.element = n ? uint32_t(n - 1) : kNoElement;
    if (!n) w.attributes &= ~kMysticSeal;
  }
  const int count = CountAttributes(w);
  Heading(p, "Abilities", std::to_string(count) + " of " + std::to_string(kMostAttributes));
  // Only the names; what the one under the mouse or the focus does stands below them.
  static int told = -1;
  const float half = (p.w - Px(10)) * 0.5f, h = Px(32);
  for (int i = 0; i < kAttributes; ++i) {
    const float x = p.x + float(i % 2) * half, top = p.y + float(i / 2) * h, right = x + half - Px(8), low = top + h - Px(4);
    const uint32_t bit = 1u << i;
    const bool on = (w.attributes & bit) != 0, may = can && (on || (count < kMostAttributes && (bit != kMysticSeal || w.element != kNoElement)));
    bool hot;
    if (Hit(id + kTraits[i].name, x, top, right, low, may, &hot)) w.attributes ^= bit;
    if (hot) canvas.dl->AddRectFilled(ImVec2(x, top), ImVec2(right, low), Rgb(kTeal, 0.45f));
    if (hot || ImGui::IsMouseHoveringRect(ImVec2(x, top), ImVec2(right, low))) told = i;
    const ImVec2 box(x + Px(18), (top + low) * 0.5f);
    canvas.dl->AddRect(ImVec2(box.x - Px(7), box.y - Px(7)), ImVec2(box.x + Px(7), box.y + Px(7)), Rgb(on ? kChosen : kSilver, may ? 0.9f : 0.35f));
    if (on) canvas.dl->AddRectFilled(ImVec2(box.x - Px(4), box.y - Px(4)), ImVec2(box.x + Px(4), box.y + Px(4)), Rgb(kChosen, can ? 1 : 0.5f));
    Text(Body(15.5f), x + Px(38), box.y, kTraits[i].name, Plain(on ? kChosen : may ? kWhite : kGrey), 0, half - Px(54));
  }
  p.y += h * 5 + Px(10);
  Words(p, told < 0 ? "Point at an ability to read what it does." : std::string(kTraits[told].name) + ": " + kTraits[told].about);
}

std::string WeaponName(int o, const save_edit::Weapon& w) {
  using namespace save_edit;
  const int rank = RankOf(o, w);
  return KindOf(o, w) == Kind::kPrize ? g_edit.game.names[size_t(o)][3] : rank < 0 ? "Unknown weapon" : g_edit.game.names[size_t(o)][size_t(rank)];
}

// The list: one line for each weapon. The dot in front of it is the one the officer carries.
void WeaponList(Pen& p, int o, bool can) {
  using namespace save_edit;
  Editor& e = g_edit;
  Draft& d = e.draft[size_t(o)];
  const float h = Px(34), row = Px(31);
  const float carried = p.x + Px(34), name = p.x + Px(76), kind = p.x + p.w * 0.47f, attack = p.x + p.w * 0.68f, element = p.x + p.w * 0.73f, abilities = p.Right() - Px(16);
  const auto head = [&](float x, const char* text, float align) { Text(Body(13), x, p.y + Px(8), text, Plain(kGrey), align); };
  head(carried, "Carried", 0.5f), head(name, "Name", 0), head(kind, "Kind", 0), head(attack, "Attack", 1), head(element, "Element", 0), head(abilities, "Abilities", 1);
  p.y += Px(22);
  for (int i = 0; i < int(d.weapons.size()); ++i) {
    const Weapon& w = d.weapons[size_t(i)];
    const Kind sort = KindOf(o, w);
    const bool known = sort != Kind::kUnknown, prize = sort == Kind::kPrize, now = e.chosen == i;
    const std::string id = "weapon" + std::to_string(i + 1);
    const float y = p.y + row * 0.5f;
    bool hot, dot;
    if (Hit(id, p.x + Px(64), p.y, p.Right(), p.y + row, true, &hot)) e.chosen = i;
    DrawRow(p.x, p.y, p.Right(), p.y + row, now ? 1 : 0.55f);
    if (now || hot) DrawFocus(p.x + Px(64), p.y, p.Right(), p.y + row, now ? 1.f : 0.4f);
    if (Hit(id + ".carry", p.x, p.y, p.x + Px(62), p.y + row, can && d.equipped != i, &dot)) d.equipped = i;
    const bool held = d.equipped == i;
    canvas.dl->AddCircle(ImVec2(carried, y), Px(7), Rgb(held || dot ? kChosen : kSilver, can || held ? 0.9f : 0.35f), 0, std::max(1.f, Px(1.4f)));
    if (held) canvas.dl->AddCircleFilled(ImVec2(carried, y), Px(4), Rgb(kChosen));
    const Ink ink = now ? Plain(kInk) : prize ? Plain(kChosen) : kRowInk;
    const auto cell = [&](float x, const std::string& text, float align) { Text(Body(15), x, y, text, Plain(now ? x < p.x + p.w * 0.8f ? kInk : kWhite : kSoft), align); };
    Text(Label(15), name, y, Capitals(WeaponName(o, w)), ink, 0, kind - name - Px(12));
    if (known) {
      int count = 0;
      for (int k = 0; k < kAttributes; ++k) count += w.attributes >> k & 1;
      cell(kind, prize ? "Mythic" : kRanks[size_t(RankOf(o, w))], 0), cell(attack, std::to_string(AttackOf(o, w)), 1);
      cell(element, w.element < kNoElement ? kElements[size_t(w.element) + 1] : "-", 0), cell(abilities, std::to_string(count), 1);
    }
    p.y += h;
  }
  if (can && d.weapons.size() < kSlots) {
    bool hot;
    if (Hit("add_weapon", p.x, p.y, p.Right(), p.y + row, true, &hot)) e.changing = true, e.cut = false, e.slot = int(d.weapons.size()), e.work = {RowOf(o, 0), 0, kNoElement, 0};
    DrawRow(p.x, p.y, p.Right(), p.y + row, 0.3f);
    if (hot) DrawFocus(p.x, p.y, p.Right(), p.y + row, 0.4f);
    Text(Label(15), carried, p.y + row * 0.5f, "+", kRowInk, 0.5f);
    Text(Label(15), name, p.y + row * 0.5f, "ADD A WEAPON", kRowInk);
    p.y += h;
  }
}

// What the chosen weapon can do, and what can be done with it.
void WeaponCard(Pen& p, int o, bool can) {
  using namespace save_edit;
  Editor& e = g_edit;
  Draft& d = e.draft[size_t(o)];
  const Weapon w = d.weapons[size_t(e.chosen)];
  const Kind kind = KindOf(o, w);
  std::string traits;
  for (int i = 0; i < kAttributes && kind != Kind::kUnknown; ++i)
    if (w.attributes >> i & 1) traits += (traits.empty() ? "" : ",  ") + std::string(kTraits[i].name);
  if (kind == Kind::kUnknown) traits = "The launcher does not know this weapon, so it stays as it is.";
  else if (traits.empty()) traits = "No abilities.";
  const bool prize = kind == Kind::kPrize, fixed = prize || kind == Kind::kUnknown;
  const float buttons = fixed ? 0 : Px(230), h = Px(48) + std::max(Px(20), Paragraph(Body(14.5f), 0, 0, p.w - Px(32) - buttons, traits, Plain(0), false)) + (prize ? Px(22) : 0);
  p.y += Px(8);
  Card(p.x, p.y, p.Right(), p.y + h, true);
  float x = p.x + Px(16);
  if (fixed) DrawLock(ImVec2(x + Px(7), p.y + Px(18)), Px(12), Rgb(kChosen)), x += Px(26);
  Text(Label(16), x, p.y + Px(20), Capitals(WeaponName(o, w)), kRowInk, 0, p.w - buttons - Px(60));
  Paragraph(Body(14.5f), p.x + Px(16), p.y + Px(36), p.w - Px(32) - buttons, traits, Plain(kSoft));
  if (prize) Text(Body(13.5f), p.x + Px(16), p.y + h - Px(18), "Won in a challenge: it cannot be changed or removed.", Plain(kAlert), 0, p.w - Px(32));
  if (!fixed) {
    x = p.Right() - Px(12);
    const float y = p.y + (h - Px(30)) * 0.5f;
    float bw = ButtonWidth("Remove");
    const bool gone = Button("weapon.remove", x -= bw, y, bw, "Remove", can && d.weapons.size() > 1);
    bw = ButtonWidth("Change");
    if (Button("weapon.change", x -= bw + Px(8), y, bw, "Change", can, true)) e.changing = true, e.cut = kind == Kind::kBeyond, e.slot = e.chosen, e.work = MakeOrdinary(o, w);
    if (gone) {
      d.weapons.erase(d.weapons.begin() + e.chosen);
      if (d.equipped == e.chosen) d.equipped = 0;
      else if (d.equipped > e.chosen) --d.equipped;
      e.chosen = std::min(e.chosen, int(d.weapons.size()) - 1);
    }
  }
  p.y += h + Px(8);
}

void OfficerPart(Pen& p, int o, bool can) {
  using namespace save_edit;
  Editor& e = g_edit;
  const Officer& now = e.set.officer[size_t(o)];
  Draft& d = e.draft[size_t(o)];
  if (e.changing) {
    Heading(p, WeaponName(o, e.work), OfficerName(o));
    if (e.cut) Words(p, "This one is stronger than what can be made here. \"Done\" brings it down to what you see below, \"Cancel\" leaves it as it is.", kAlert), p.y += Px(10);
    EditWeapon(p, o, e.work, can);
    return;
  }
  const std::string why = WhyNot(o);
  Heading(p, OfficerName(o));
  if (!why.empty()) {
    Notice(p, why);
    if (now.state == State::kNoRecord || now.state == State::kStrange) return;
    can = false;
  }
  const float y = Row(p, "Level", d.level > now.level ? "Every new level brings one more skill, in the order of the game's skill tree." : d.level < now.level ? "The skills that this level is too low for are forgotten." : "", "", can);
  Bar("level", p.x + p.w * 0.30f, p.Right() - Px(10), y, 1, kTopLevel, &d.level, can);
  Heading(p, "Weapons", std::to_string(d.weapons.size()) + " of " + std::to_string(kSlots));
  if (e.chosen < 0 || e.chosen >= int(d.weapons.size())) e.chosen = std::clamp(d.equipped, 0, std::max(0, int(d.weapons.size()) - 1));
  WeaponList(p, o, can);
  if (!d.weapons.empty() && !e.changing) WeaponCard(p, o, can);
}

void EveryonePart(Pen& p, bool can) {
  using namespace save_edit;
  Editor& e = g_edit;
  int ready = 0;
  for (int o = 0; o < kOfficers; ++o) ready += WhyNot(o).empty();
  Heading(p, "All officers");
  Words(p, "Pick an officer on the left to change the level and the weapons, or give all of them the same level here.");
  p.y += Px(10);
  const float y = Row(p, "One level for all", "Every officer you can play gets this level, higher or lower than now. The weapons stay as they are.", "", can);
  if (Bar("everyone", p.x + p.w * 0.40f, p.Right() - Px(10), y, 1, kTopLevel, &e.everyone, can)) e.ask = false;
  const std::string all = std::to_string(ready) + " officers", level = "level " + std::to_string(e.everyone);
  if (!e.ask) {
    const std::string name = "Set all to " + level + " ...";
    if (Button("everyone.set", p.x, p.y, ButtonWidth(name), name, can && ready > 0, true)) e.ask = true;
    p.y += Px(44);
  } else {
    Notice(p, "Set " + all + " to " + level + "?" + (ready < kOfficers ? " " + std::to_string(kOfficers - ready) + " are left out: they are grey in the list." : "") + " Nothing is written before you press \"Save changes\".");
    float w = ButtonWidth("Yes, all of them");
    if (Button("everyone.yes", p.x, p.y, w, "Yes, all of them", can, true)) {
      for (int o = 0; o < kOfficers; ++o)
        if (WhyNot(o).empty()) e.draft[size_t(o)].level = e.everyone;
      e.ask = false, e.message.clear();
    }
    const float x = p.x + w + Px(10);
    w = ButtonWidth("Cancel");
    if (Button("everyone.no", x, p.y, w, "Cancel")) e.ask = false;
    p.y += Px(44);
  }
  Heading(p, "Good to know");
  for (const char* line : {"Mythic weapons and king horses can only be won in the game. The ones you have stay as they are.",
                           "Before anything is written, all your save files are copied. The copy is in the list under Backups."}) {
    Glow(ImVec2(p.x + Px(8), p.y + Px(10)), Px(5), Px(5), Rgb(kChosen));
    Pen line_pen{p.x + Px(24), p.y, p.w - Px(24)};
    Words(line_pen, line);
    p.y = line_pen.y + Px(8);
  }
}

void OfficerList(float x0, float y0, float x1, float y1) {
  using namespace save_edit;
  Editor& e = g_edit;
  static const std::pair<const char*, std::vector<int>> kKingdoms[] = {
      {"Wei", {0, 1, 2, 3, 4, 17, 18, 19, 20, 21, 22, 38}}, {"Wu", {5, 6, 7, 8, 9, 23, 24, 25, 26, 27, 28, 29, 39, 44}},
      {"Shu", {10, 11, 12, 13, 14, 30, 31, 32, 33, 34, 40, 43}}, {"Others", {15, 16, 35, 36, 37, 41, 42, 45, 46, 47, 48, 49, 50}}};
  ImGui::SetCursorScreenPos(ImVec2(x0, y0));
  ImGui::SetNextItemWidth(x1 - x0);
  ImGui::InputTextWithHint("##search", "Find an officer", e.search, sizeof e.search);
  ImGui::SetCursorScreenPos(ImVec2(x0, y0 + Px(38)));
  ImGui::BeginChild("officers", ImVec2(x1 - x0, y1 - y0 - Px(38)), ImGuiChildFlags_NavFlattened);
  ImDrawList* const keep = canvas.dl;
  canvas.dl = ImGui::GetWindowDrawList();
  const ImVec2 at = ImGui::GetCursorScreenPos();
  const float w = ImGui::GetContentRegionAvail().x - Px(4), h = Px(28);
  float y = at.y;
  const std::string find = Capitals(Trim(e.search));
  const auto line = [&](const std::string& id, int who, const std::string& name, const std::string& right, bool grey, bool changed) {
    bool hot;
    if (Hit("officer." + id, at.x, y, at.x + w, y + h - Px(2), true, &hot) && e.who != who) e.who = who, e.chosen = -1, e.ask = false;
    if (e.who == who || hot) DrawFocus(at.x, y, at.x + w, y + h - Px(2), e.who == who ? 1.f : 0.45f);
    const float mid = y + (h - Px(2)) * 0.5f;
    Text(Body(15), at.x + Px(12), mid, name, Plain(e.who == who ? kInk : grey ? kGrey : kWhite), 0, w - Px(100));
    Text(Body(13), at.x + w - Px(10), mid, right, Plain(changed ? kChosen : e.who == who ? kWhite : kGrey), 1);
    y += h;
  };
  if (find.empty()) line("all", -1, "All officers", "", false, false), y += Px(6);
  int shown = 0;
  for (const auto& [kingdom, list] : kKingdoms) {
    bool titled = false;
    for (const int o : list) {
      const std::string name = OfficerName(o);
      if (!find.empty() && Capitals(name).find(find) == std::string::npos) continue;
      if (!titled) Text(Label(13.5f), at.x + Px(4), y + Px(12), Capitals(kingdom), Plain(kSilver)), y += Px(26), titled = true;
      const std::string why = WhyNot(o);
      const State state = e.set.officer[size_t(o)].state;
      const bool level = state != State::kNoRecord && state != State::kStrange, changed = LevelChanged(o) || WeaponsChanged(o);
      const Entry* entry = o >= kStock ? FindEntry(KeyOf(o)) : nullptr;
      const std::string right = entry && !entry->installed ? "not installed" : entry && IniValue(entry->to) != entry->to.on ? "off" : !level ? "nothing saved" : state == State::kLocked ? "locked" : state == State::kInBattle ? "in a battle" : "Level " + std::to_string(e.draft[size_t(o)].level);
      line(KeyOf(o), o, name, right, !why.empty(), changed), ++shown;
    }
    if (titled) y += Px(8);
  }
  if (!shown) Text(Body(14), at.x + Px(12), y + Px(14), "Nobody of that name.", Plain(kGrey));
  ImGui::SetCursorScreenPos(ImVec2(at.x, y));
  ImGui::Dummy(ImVec2(1, 1));
  ImGui::EndChild();
  canvas.dl = keep;
}

void EditPage(Pen p, float bottom) {
  Editor& e = g_edit;
  if (!e.read || (!ImGui::IsAnyMouseDown() && ImGui::GetTime() - e.checked > 1)) ReadEditor();
  if (!e.set.problem.empty()) return Notice(p, e.set.problem);
  if (app.running) Notice(p, "The game is running, so you can only look. Close it to change something.");
  if (!e.game.problem.empty()) Notice(p, e.game.problem);
  const bool can = !app.running;
  const float foot = bottom - Px(62), list = Px(270), top = p.y;
  // While a weapon is changed, "Done" or "Cancel" comes first.
  const bool changing = e.changing;
  const float strength = canvas.alpha;
  if (changing) canvas.alpha *= 0.45f;
  ImGui::BeginDisabled(changing);
  OfficerList(p.x, top, p.x + list, foot);
  ImGui::EndDisabled();
  canvas.alpha = strength;

  ImGui::SetCursorScreenPos(ImVec2(p.x + list + Px(20), top));
  ImGui::PushID(e.who * 2 + changing);
  ImGui::BeginChild("officer", ImVec2(p.w - list - Px(20), foot - top), ImGuiChildFlags_NavFlattened);
  ImDrawList* const keep = canvas.dl;
  canvas.dl = ImGui::GetWindowDrawList();
  const ImVec2 at = ImGui::GetCursorScreenPos();
  Pen in{at.x, at.y, ImGui::GetContentRegionAvail().x - Px(14)};
  if (e.who < 0) EveryonePart(in, can);
  else OfficerPart(in, e.who, can);
  ImGui::SetCursorScreenPos(ImVec2(in.x, in.y + Px(8)));
  ImGui::Dummy(ImVec2(1, 1));
  ImGui::EndChild();
  ImGui::PopID();
  canvas.dl = keep;

  // What will be written, and the button for it.
  const int count = ChangedOfficers();
  float y = foot + Px(10);
  Fade(p.x, y - Px(6), p.Right(), y - Px(5), Rgb(kSilver, 0.5f), Rgb(kSilver, 0.05f));
  if (changing) {
    float x = p.Right(), bw = Px(140);
    const bool fresh = e.who >= 0 && e.slot >= int(e.draft[size_t(e.who)].weapons.size());
    if (Button("weapon.done", x -= bw, y, bw, "Done", can, true)) {
      Draft& d = e.draft[size_t(e.who)];
      if (fresh) d.weapons.push_back(e.work);
      else d.weapons[size_t(e.slot)] = e.work;
      e.chosen = e.slot, e.changing = false;
    }
    if (Button("weapon.cancel", x -= bw + Px(8), y, bw, "Cancel")) e.changing = false;
    return;
  }
  const float w = ButtonWidth("Save changes"), u = ButtonWidth("Undo");
  const bool failed = !e.good && !e.message.empty();
  if (count && e.good) e.message.clear();  // what did not work stays to be read
  if (Button("save_changes", p.Right() - w, y, w, "Save changes", can && count > 0, true) && (!app.still || app.may_write)) SaveDrafts();
  if (count && Button("undo", p.Right() - w - Px(8) - u, y, u, "Undo", can)) ForgetDrafts(), e.good = true, e.message.clear();
  const std::string text = failed ? e.message : count ? std::to_string(count) + (count == 1 ? " officer is" : " officers are") + " changed, not saved yet." : !e.message.empty() ? e.message : "Nothing changed.";
  const float room = p.w - w - (count ? u + Px(8) : 0) - Px(50);
  if (!e.message.empty()) DrawTick(ImVec2(p.x + Px(10), y + Px(15)), Px(7), e.good ? 0 : 1, false);
  Text(Body(14), p.x + Px(28), y + Px(15), text, Plain(failed ? kAlert : count ? kChosen : e.message.empty() ? kGrey : e.good ? kGood : kAlert), 0, room);
}
