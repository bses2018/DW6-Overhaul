#pragma once
// Part of slot42_content.cpp: the lists of officers in the menus.
//
// A kingdom is a row of 13 cells in the table at 0x716A2C, in officer select (Free Mode, Challenge, two players), in the
// officer viewer of the gallery and in the strip of faces that both draw. Wu is full. So a kingdom can have up to 16
// officers here: the 4 x 13 cells of the two screens and of the strip stay where they are, but the rows are stored without
// gaps, and a row starts where the ones before it end (RowStart). All of that is written only when a kingdom has more than
// 13; Musou mode has cells of its own and only stock officers.
//
// The limit is the 52 cells, 41 + 11 officers. Whoever comes after that stays out of the lists. How to get more:
// docs/re/character_import.md, section 12.

constexpr uintptr_t kKingdoms = 0x00716A2C;  // 4 rows of 13 officers, filled up with "nobody"
enum { kKingdomRows = 4, kKingdomRow = 13, kLongRow = 16, kCells = kKingdomRows * kKingdomRow };
constexpr int kNoKingdom = 4;                // what the game's own lookup says about "nobody"

struct OfficerList {
  uint8_t officer[kLongRow];
  int count;
} g_lists[kKingdomRows];

int* Ints(void* base, uint32_t offset) { return reinterpret_cast<int*>(static_cast<uint8_t*>(base) + offset); }
bool IsOpen(int officer) { return Slot42Records()[officer * kOfficerRecord + 0xA4] != 0; }

// The stock rows, then every added officer at the end of his own. False: one of them is longer than a stock row.
bool MakeLists(uint32_t guests) {
  int cells = 0;
  bool fits = true;
  const auto* stock = reinterpret_cast<const uint8_t*>(kKingdoms);
  for (int k = 0; k < kKingdomRows; ++k) {
    g_lists[k] = {};
    for (int i = 0; i < kKingdomRow; ++i)
      if (stock[k * kKingdomRow + i] < kStockOfficers) g_lists[k].officer[g_lists[k].count++] = stock[k * kKingdomRow + i];
    cells += g_lists[k].count;
  }
  for (int g = 0; g < kGuests; ++g) {
    if (!(guests >> g & 1)) continue;
    OfficerList& list = g_lists[kGuestTable[g].kingdom];
    if (list.count == kLongRow || cells == kCells) {
      LOG("%s: no place left in the officer lists - officer %d cannot be chosen", kGuestTable[g].key, OfficerOf(g));
      continue;
    }
    list.officer[list.count++] = static_cast<uint8_t>(OfficerOf(g));
    ++cells;
    fits &= list.count <= kKingdomRow;
  }
  return fits;
}

void* g_orig_kingdom;
int __cdecl Hook_KINGDOM(int officer) {
  if (officer < kStockOfficers) return reinterpret_cast<int(__cdecl*)(int)>(g_orig_kingdom)(officer);
  for (int k = 0; k < kKingdomRows; ++k)
    for (int i = 0; i < g_lists[k].count; ++i)
      if (g_lists[k].officer[i] == officer) return k;
  return kNoKingdom;
}

// ---- officer select ---------------------------------------------------------------
// The screen: player at 0x30, both players' officers from 0x18, rows in use 0x34, officers of a row 0x38, its kingdom 0x48,
// the cells 0x58, the row chosen 0x128 and the place in each row 0x12C. A row is there once an officer of it is unlocked.
void __cdecl SelectRows(uint8_t* screen) {  // FUN_005a7890
  const int nobody = static_cast<int>(g_last_officer) + 1;
  const int player = *Ints(screen, 0x30), other = player == 1 ? *Ints(screen, 0x18) : nobody;
  int *rows = Ints(screen, 0x34), *count = Ints(screen, 0x38), *kingdom = Ints(screen, 0x48), *cells = Ints(screen, 0x58),
      *place = Ints(screen, 0x12C);
  *rows = *Ints(screen, 0x128) = 0;
  std::fill_n(cells, static_cast<int>(kCells), nobody);
  for (int i = 0; i < kKingdomRows; ++i) count[i] = place[i] = 0, kingdom[i] = kNoKingdom;
  int of_row[kKingdomRows][kLongRow];
  for (int officer = 0; officer < nobody; ++officer) {
    if (officer == other || !IsOpen(officer)) continue;
    const int k = Hook_KINGDOM(officer);
    if (k == kNoKingdom) continue;
    int row = 0;
    while (row < *rows && kingdom[row] != k) ++row;
    if (row == *rows) kingdom[(*rows)++] = k;
    of_row[row][count[row]++] = officer;
  }
  for (int row = 0; row < *rows; ++row) cells = std::copy_n(of_row[row], count[row], cells);
  // First Zhao Yun, then the officer this player had.
  for (const int officer : {10, Ints(screen, 0x18)[player]})
    for (int row = 0; row < *rows; ++row)
      for (int i = 0; i < count[row]; ++i)
        if (of_row[row][i] == officer) *Ints(screen, 0x128) = row, place[row] = i;
}
NAKED Hook_SELECTROWS() {  // call FUN_005a7890, ESI = screen
  __asm {
    push esi
    call SelectRows
    pop ecx
    ret
  }
}

// ---- where a row starts --------------------------------------------------------------
NAKED RowStart() {  // EAX = row, EDX = how many each row has -> EAX; the rest stays, also the SSE registers
  __asm {
    push ecx
    xor ecx, ecx
  next:
    sub eax, 1
    js done
    add ecx, [edx + eax * 4]
    jmp next
  done:
    mov eax, ecx
    pop ecx
    ret
  }
}
// mov ecx,eax; imul ecx,ecx,13
#define ROW_ECX(name, counts) \
  NAKED name() {              \
    __asm push eax            \
    __asm push edx            \
    __asm lea edx, counts     \
    __asm call RowStart       \
    __asm mov ecx, eax        \
    __asm pop edx             \
    __asm pop eax             \
    __asm ret                 \
  }
ROW_ECX(RowEcx_EBP, [ebp + 0x38])
ROW_ECX(RowEcx_EDI, [edi + 0x38])
ROW_ECX(Hook_GALLERYCELL1, [esi + 0x2510])
ROW_ECX(Hook_GALLERYCELL2, [ebp + 0x9BC])
#undef ROW_ECX
NAKED RowEax_EDI() {  // mov eax,ecx; imul eax,eax,13
  __asm {
    push edx
    mov eax, ecx
    lea edx, [edi + 0x38]
    call RowStart
    pop edx
    ret
  }
}
NAKED RowEdx_EBP() {  // imul edx,edx,13; add eax,edx
  __asm {
    push eax
    mov eax, edx
    lea edx, [ebp + 0x38]
    call RowStart
    mov edx, eax
    pop eax
    add eax, edx
    ret
  }
}
void (*const Hook_SELECTCELL1)() = RowEax_EDI;
void (*const Hook_SELECTCELL2)() = RowEcx_EBP;
void (*const Hook_SELECTCELL3)() = RowEcx_EBP;
void (*const Hook_SELECTCELL4)() = RowEdx_EBP;
void (*const Hook_SELECTCELL5)() = RowEcx_EBP;
void (*const Hook_SELECTCELL6)() = RowEcx_EBP;
void (*const Hook_SELECTCELL7)() = RowEcx_EBP;
void (*const Hook_SELECTCELL8)() = RowEcx_EBP;
void (*const Hook_SELECTCELL9)() = RowEdx_EBP;
void (*const Hook_SELECTCELL10)() = RowEcx_EBP;
void (*const Hook_SELECTCELL11)() = RowEax_EDI;
void (*const Hook_SELECTCELL12)() = RowEcx_EDI;
void (*const Hook_SELECTCELL13)() = RowEcx_EDI;
void (*const Hook_SELECTCELL14)() = RowEcx_EDI;
NAKED Hook_SELECTFILL() {  // add ebp,4; add ebx,0x34: the next row; EBP = its kingdom in the screen, EBX = its cells
  __asm {
    push eax
    mov eax, [ebp - 0x10]
    lea ebx, [ebx + eax * 4]
    pop eax
    add ebp, 4
    ret
  }
}

// ---- the strip of faces ----------------------------------------------------------------
// 13 pictures from 0x4A4, 0x34 bytes each; then the chosen one at its full size, and the frame around it. 0x480 state
// (0 opens, 1 closes, 2 is there, 10 changes the kingdom), 0x484 its time, 0x4A0 row, 0x7B0 officers of a row, 0x7C0 the
// cells, 0x890 the place, 0x894 for each place the time in which it gets small again, 0x8C8 the frame's time.
constexpr uint32_t kFace = 0x34, kFaces = 0x4A4, kChosen = kFaces + kKingdomRow * kFace, kFrame = kChosen + kFace;
constexpr int kMoreFaces = kLongRow - kKingdomRow;
alignas(16) uint8_t g_more_faces[kMoreFaces][kFace];
int g_more_time[kMoreFaces];
const void* g_time_strip;  // whose strip and row they belong to
int g_time_row;

NAKED Hook_STRIPFILL() {  // mov ebx,[edx]; imul edi,edi,13: EAX = strip, EDI = row
  __asm {
    push eax
    push edx
    lea edx, [eax + 0x7B0]
    mov eax, edi
    call RowStart
    mov edi, eax
    pop edx
    pop eax
    mov ebx, [edx]
    ret
  }
}
NAKED Hook_STRIPTIME() {  // mov dword [eax+ecx*4+0x894],16; behind the 13th place there is something else
  __asm {
    cmp ecx, kKingdomRow
    jge more
    mov dword ptr [eax + ecx * 4 + 0x894], 16
  more:
    ret
  }
}

struct Face {  // as the game draws it
  uint8_t head[4], flags, kind, pad[2];
  const void* texture;
  float u0, v0, u1, v1;
  uint8_t colour[3], alpha;
  float x0, y0, x1, y1, more;
};
static_assert(sizeof(Face) == kFace && offsetof(Face, alpha) == 0x1F && offsetof(Face, y1) == 0x2C);

void Place(Face& f, const void* texture, int cell, float x, float size, uint8_t alpha) {
  f.flags &= 0x7F;
  f.texture = texture;
  f.u0 = static_cast<float>(cell % 4) * 0.25f;
  f.v0 = static_cast<float>(cell / 4 * 184) / 2048;
  f.u1 = f.u0 + 0.25f;
  f.v1 = f.v0 + 184.0f / 2048;
  f.x0 = x - 32 * size;
  f.x1 = x + 32 * size;
  f.y0 = 536 - 92 * size;
  f.y1 = 536 + 92 * size;
  f.alpha = alpha;
}

// FUN_0055d3a0 for a row of any length. The game's own one draws the rows up to 13; the test compares both.
void DrawFaces(uint8_t* strip) {
  constexpr float kHalfPi = 1.5707964f;
  const int state = *Ints(strip, 0x480), time = *Ints(strip, 0x484), row = *Ints(strip, 0x4A0), chosen = *Ints(strip, 0x890);
  const int* counts = Ints(strip, 0x7B0);
  const int count = std::min<int>(counts[row], kLongRow), more = std::max(0, count - kKingdomRow);
  const int* cells = Ints(strip, 0x7C0);
  for (int i = 0; i < row; ++i) cells += counts[i];
  if (g_time_strip != strip || g_time_row != row || state == 0) std::fill(std::begin(g_more_time), std::end(g_more_time), 0);
  g_time_strip = strip, g_time_row = row;
  for (int i = 0; i < more; ++i) {
    g_more_time[i] = std::max(0, g_more_time[i] - 1);
    if (state == 2 && chosen == kKingdomRow + i) g_more_time[i] = 16;
  }

  float open = 1;                                     // the faces come out of the first one
  if (state == 0 || state == 10) {
    const int t = state ? time : time - 0x22;
    open = t < 0 ? 0 : std::sin(static_cast<float>(t) / 14 * kHalfPi);
  }
  const float fade = state == 1 ? std::cos(static_cast<float>(time) / 24 * kHalfPi) : open;
  const auto alpha = static_cast<uint8_t>(static_cast<int>(255 * fade));
  // As wide as a full stock row: 13 faces are 44 apart, 14 a little less.
  const float step = (more ? 44.0f * (kKingdomRow - 1) / static_cast<float>(count - 1) : 44.0f) * open;

  struct Item { int place; float size; } items[kLongRow];
  for (int i = 0; i < count; ++i) {
    const int left = i < kKingdomRow ? Ints(strip, 0x894)[i] : g_more_time[i - kKingdomRow];
    items[i] = {i, 0.75f + 0.25f / 16 * static_cast<float>(left)};
  }
  std::stable_sort(items, items + count, [](const Item& a, const Item& b) { return a.size < b.size; });

  Face* const faces = reinterpret_cast<Face*>(strip + kFaces);
  Face &big = *reinterpret_cast<Face*>(strip + kChosen), &frame = *reinterpret_cast<Face*>(strip + kFrame);
  big.flags |= 0x80;                                  // 0x80: not drawn
  frame.flags |= 0x80;
  const uint8_t* pack = **reinterpret_cast<const uint8_t** const*>(0x75C588);
  const void* const* textures = *reinterpret_cast<const void* const* const*>(pack + 0x10);
  for (int i = 0; i < std::max<int>(count, kKingdomRow); ++i) {
    Face& face = i < more ? *reinterpret_cast<Face*>(g_more_faces[i]) : faces[i - more];  // the smallest ones first
    if (i >= count) {
      face.flags |= 0x80;
      continue;
    }
    if (i < more) std::memcpy(&face, faces, kFace);   // its fixed parts
    const int place = items[i].place, guest = cells[place] - kStockOfficers;
    int cell = cells[place], sheet = 33;
    if (guest >= 0 && guest < kGuests) {
      cell = g_strip_cell[guest];
      if (cell & kOwnSheet) {
        const bool own = g_art[guest] && TextureCount(pack) > kSheetPlate;
        cell = own ? OwnCell(guest) : g_stand_in[guest];
        if (own) sheet = kSheetStrip;
      }
    }
    const float x = 300 + static_cast<float>(place) * step;
    Place(face, textures[sheet], cell, x, items[i].size, alpha);
    face.kind = 5;
    if (place != chosen || (state != 1 && state != 2)) continue;
    face.flags |= 0x80;
    Place(big, textures[sheet], cell, x, 1, alpha);
    if (state != 2) continue;
    const float wave = std::sin(static_cast<float>(*Ints(strip, 0x8C8) % 60) / 60 * 4 * kHalfPi);
    Place(frame, textures[33], 41, x, 1, static_cast<uint8_t>(static_cast<int>(160 + 48 * wave)));
    frame.x0 = x - 40, frame.x1 = x + 40, frame.y0 = 421, frame.y1 = 651;
  }
}

bool __cdecl DrawLongRow(uint8_t* strip) {
  const bool is_long = Ints(strip, 0x7B0)[*Ints(strip, 0x4A0)] > kKingdomRow;
  if (is_long) DrawFaces(strip);
  else if (g_time_strip == strip) g_time_strip = nullptr;
  return is_long;
}
NAKED Hook_STRIPDRAW() {  // call FUN_0055d3a0, EDI = strip
  __asm {
    push edi
    call DrawLongRow
    add esp, 4
    test al, al
    jne done
    mov eax, 0x55D3A0
    jmp eax
  done:
    ret
  }
}
NAKED Hook_STRIPROW() {  // imul eax,eax,13; mov edx,[0x75C588]: the game's own drawing; EAX = row, EDI = strip
  __asm {
    lea edx, [edi + 0x7B0]
    call RowStart
    mov edx, ds:[0x75C588]
    ret
  }
}

// The list of pictures to draw: pairs of first and end, the last one is null.
struct DrawList {
  uint8_t before[0x2010];
  const void** end;
  int count;
};
void __cdecl AddMoreFaces(DrawList* list, uint8_t* strip) {
  const int more = Ints(strip, 0x7B0)[*Ints(strip, 0x4A0)] - kKingdomRow;
  if (more <= 0 || strip != g_time_strip || list->count >= 0x3FF) return;
  list->end[0] = g_more_faces;
  list->end[1] = g_more_faces + std::min(more, kMoreFaces);
  list->end += 2;
  ++list->count;
  list->end[0] = nullptr;
}
NAKED Hook_STRIPLIST() {  // lea ecx,[edx+0x4A4], between cmp [eax+0x2014],0x3FF and its jump: EAX = list, EDX = strip
  __asm {
    push eax
    push edx
    push edx
    push eax
    call AddMoreFaces
    add esp, 8
    pop edx
    pop eax
    lea ecx, [edx + 0x4A4]
    cmp dword ptr [eax + 0x2014], 0x3FF
    ret
  }
}

// ---- gallery -----------------------------------------------------------------------
// The officer viewer: the strip, then the row 0x8D4, the place in each row 0x8D8, the cells 0x8E8, how many rows have
// somebody 0x9B8 and how many officers each has 0x9BC.
void __stdcall GalleryRows(uint8_t* viewer, int chosen) {  // FUN_005e5fb0
  const int nobody = static_cast<int>(g_last_officer) + 1;
  int *count = Ints(viewer, 0x9BC), *cells = Ints(viewer, 0x8E8), *place = Ints(viewer, 0x8D8);
  int rows = 0, n = 0;
  std::fill_n(cells, static_cast<int>(kCells), nobody);
  for (int k = 0; k < kKingdomRows; ++k) {
    count[k] = 0;
    for (int i = 0; i < g_lists[k].count; ++i)
      if (IsOpen(g_lists[k].officer[i])) cells[n++] = g_lists[k].officer[i], ++count[k];
    rows += count[k] != 0;
  }
  *Ints(viewer, 0x9B8) = rows;
  std::fill_n(place, rows, 0);
  n = 0;
  bool found = false;
  for (int k = 0; k < rows; n += count[k++])
    for (int i = 0; i < count[k] && !found; ++i)
      if (cells[n + i] == chosen) *Ints(viewer, 0x8D4) = k, place[k] = i, found = true;

  *Ints(viewer, 0x8D0) = 0;
  std::fill_n(Ints(viewer, 0x7B0), static_cast<int>(kKingdomRows), 0);
  n = 0;
  for (int k = 0; k < rows; ++k) {
    Ints(viewer, 0x490)[k] = k;
    Ints(viewer, 0x7B0)[k] = count[k];
    std::copy_n(cells + n, count[k], Ints(viewer, 0x7C0) + n);
    n += count[k];
  }
  *Ints(viewer, 0x48C) = rows;
  const int row = *Ints(viewer, 0x8D4);
  *Ints(viewer, 0x4A0) = row;
  *Ints(viewer, 0x890) = place[row];
  *Ints(viewer, 0x480) = *Ints(viewer, 0x484) = *Ints(viewer, 0x8C8) = 0;
  viewer[0x8CC] = 1;
  std::fill_n(Ints(viewer, 0x894), static_cast<int>(kKingdomRow), 0);
}
constexpr auto Hook_GALLERYROWS = GalleryRows;

// "Next officer" on the pages of the gallery goes through a flat list of 41, with a mask of the pages of each officer
// behind it in the screen. With more officers both are here.
uint32_t g_pages[kOfficers];
int g_flat[kOfficers], g_flat_count;
void __stdcall GalleryPages(uint8_t* screen) {  // FUN_005e3800
  reinterpret_cast<void(__stdcall*)(uint8_t*)>(0x5E3800)(screen);
  std::copy_n(Ints(screen, 0x13104), kStockOfficers, g_pages);
  // Viewer, menu, weapons and skills. Not the story (0x10) and the voices (0x20), which only the game's own have.
  for (int c = kStockOfficers; c <= static_cast<int>(g_last_officer); ++c) g_pages[c] = IsOpen(c) ? 0x0F : 0;
  g_flat_count = 0;
  for (const OfficerList& list : g_lists)
    for (int i = 0; i < list.count; ++i) g_flat[g_flat_count++] = list.officer[i];
}
constexpr auto Hook_GALLERYPAGES = GalleryPages;

int __cdecl NextOfficer(uint8_t* screen, int forward) {
  const uint32_t page = *Ints(screen, 0x13014);
  const int now = static_cast<int>(std::find(g_flat, g_flat + g_flat_count, *Ints(screen, 0x13020)) - g_flat);
  if (now == g_flat_count || page > 5) return 0;
  for (int i = 1; i <= g_flat_count; ++i) {
    const int at = (now + (forward & 0xFF ? i : g_flat_count - i)) % g_flat_count;
    if (g_pages[g_flat[at]] >> page & 1) return g_flat[at];
  }
  return g_flat[now];
}
void* g_orig_nextofficer;
NAKED Hook_NEXTOFFICER() {  // FUN_005e25b0(forward), ESI = screen
  __asm {
    push [esp + 4]
    push esi
    call NextOfficer
    add esp, 8
    ret 4
  }
}
// FUN_005e3500 makes the menu of an officer's pages from his mask in the screen; the added ones borrow officer 0's.
void* g_orig_pagemenu;
NAKED Hook_PAGEMENU() {  // EAX = officer, EDX = screen
  __asm {
    cmp eax, kOfficer0
    jl stock
    cmp eax, g_last_officer
    ja stock
    push edx
    push dword ptr [edx + 0x13104]
    mov eax, g_pages[eax * 4]
    mov [edx + 0x13104], eax
    xor eax, eax
    call dword ptr [g_orig_pagemenu]
    pop ecx
    pop edx
    mov [edx + 0x13104], ecx
    ret
  stock:
    jmp dword ptr [g_orig_pagemenu]
  }
}
