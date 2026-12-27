// The added officers on the loading screen. Its later pages describe the players' officers: entry 50 + officer of
// loading_e.mes (FUN_005AB390, 0x5AB57A). That file has the 41 officers of the game and one more line; what follows are the
// texts of battles 51-63 (docs/re/story_text.md 2.4), so an added officer was given a piece of somebody else's story.
// The texts here are our own: Warriors Orochi 3 has none of this kind.
#include "game/officer_texts.h"

#include <cstdint>
#include <iterator>

#include "core/hooks.h"
#include "core/log.h"
#include "game/slot42_guests.h"

namespace dw6::game {
namespace {

// Name, line break, text: as the game's own, which have 196 to 441 characters.
constexpr const char* kTexts[] = {
    "Meng Huo\n"
    "King of the Nanman, the tribes of the jungles south of Shu. Proud, stubborn and fiercely loved by his people, he rose "
    "against Shu after the death of Liu Bei. Zhuge Liang defeated and captured him seven times and set him free each time, "
    "until Meng Huo gave his word that the south would never rebel again. In battle he has the strength of a wild beast.",

    "Orochi\n"
    "The Serpent King, a demon of boundless strength who does not belong to this world. Weary of an existence without a "
    "worthy opponent, he tore time and space apart and dragged the heroes of many ages into a realm of his own, only to "
    "test himself against them. He rarely speaks, and he welcomes anyone strong enough to end him.",

    "Jiang Wei\n"
    "An officer of Wei who came over to Shu during the first northern campaign, when Zhuge Liang recognized his gifts and "
    "made him his student. After his master's death he carried on the fight for the restoration of the Han, leading one "
    "campaign after another against Wei. Even after Shu had surrendered, he would not give up its cause.",

    "Da Qiao\n"
    "The elder of the two Qiao sisters, whose beauty was famous throughout the lands of the south. She became the wife of "
    "Sun Ce, the Little Conqueror, while her sister Xiao Qiao married his sworn brother Zhou Yu. Gentle and modest, she "
    "dislikes war, yet she goes into battle to stand beside the man she loves.",

    "Orochi X\n"
    "The Serpent King, risen from the dead. Dark rites and the souls of the fallen gave Orochi a new body, and with it a "
    "power beyond anything he had wielded in life. Whatever restraint he once knew is gone. Heaven itself sent its warriors "
    "to stop him, and even they could not be sure that he can be killed a second time.",

    "Da Ji\n"
    "A fox spirit in the shape of a beautiful woman. Long ago she bewitched the last king of Shang and brought his dynasty "
    "to ruin for her own amusement. She serves Orochi as his strategist, and is as playful as she is cruel. Those who trust "
    "her smile seldom notice the trap until it has closed behind them.",

    "Kiyomori\n"
    "Kiyomori Taira, head of the Taira clan and once the most powerful man in Japan. He crushed his rivals, the Minamoto, "
    "and placed his own grandson on the throne. His hunger for power did not end with his death: he returned as a sorcerer "
    "of the demon army, and swings his giant prayer beads like a wrecking ball.",

    "Sun Wukong\n"
    "The Monkey King, born from a stone. He learned the secrets of magic, stole the peaches of immortality and challenged "
    "all of heaven, until he was buried beneath a mountain for five hundred years. Quick, boastful and never still for "
    "long, he rides on a cloud and fights with a staff that grows and shrinks at his command.",

    "Tadakatsu\n"
    "Tadakatsu Honda, the greatest warrior in the service of Ieyasu Tokugawa. It is said that he fought in more than fifty "
    "battles and never once was wounded. His spear Tonbo-giri was so sharp that a dragonfly landing on its blade was cut in "
    "two. Calm and loyal, he seeks only an opponent who is his equal, and Lu Bu may well be that man.",

    "Keiji\n"
    "Keiji Maeda, a wild and generous warrior known in all of Japan for his love of brawls, fine clothes and grand "
    "gestures. He cares nothing for rank or wealth and joins whichever side promises the more interesting fight. With his "
    "great pike in hand, he rides Matsukaze, a horse that would carry nobody else.",
};
constexpr uint32_t kBuffer = 0x258;  // of the page, with the closing zero (0x5AB595)

constexpr bool TheyFit() {
  for (const char* text : kTexts) {
    uint32_t n = 0;
    while (text[n])
      if (++n >= 442) return false;
  }
  return true;
}
static_assert(TheyFit() && kBuffer > 442);

const char* __cdecl TextOf(uint32_t officer) {
  const uint32_t guest = officer - kStockOfficers;
  return guest < std::size(kTexts) ? kTexts[guest] : nullptr;
}

constexpr uintptr_t kSite = 0x5AB57E, kStockWay = 0x5AB584, kHaveText = 0x5AB593;

__declspec(naked) void Hook_Text() {  // add eax,0x32; cmp eax,[ecx+0x28]
  __asm {
    push ecx
    push eax
    call TextOf
    test eax, eax
    jnz ours
    pop eax
    pop ecx
    add eax, 0x32
    cmp eax, dword ptr [ecx+0x28]
    push kStockWay
    ret
  ours:
    add esp, 8
    push kHaveText
    ret
  }
}

}  // namespace

const char* OfficerText(int officer) { return TextOf(static_cast<uint32_t>(officer)); }

bool InstallOfficerTexts() {
  static constexpr uint8_t stock[] = {0x83, 0xC0, 0x32, 0x3B, 0x41, 0x28, 0x72, 0x07};
  static constexpr uint8_t push[] = {0x6A, 0x01, 0x68, 0x58, 0x02, 0x00, 0x00};
  if (!hooks::Matches(kSite, stock, sizeof(stock)) || !hooks::Matches(kHaveText, push, sizeof(push))) {
    LOG("officer texts: the loading screen does not match - not changed");
    return false;
  }
  uint8_t jump[6] = {0xE9, 0, 0, 0, 0, 0x90};
  *reinterpret_cast<int32_t*>(jump + 1) = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&Hook_Text) - (kSite + 5));
  return hooks::WriteMemory(reinterpret_cast<void*>(kSite), jump, sizeof(jump));
}

}  // namespace dw6::game
