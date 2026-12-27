// SPDX-License-Identifier: GPL-2.0-or-later
// Names that the overhaul itself gives (src/game/slot42_guests.h, mythic_weapons.cpp, weapon_names.cpp say the same;
// tests/save_edit_test.cpp compares them). The names of the game's own weapons are read from the player's DW6_WIN.exe.
#pragma once
#include <cstdint>

namespace save_edit {

struct Named {
  const char* key;
  const char* mythic;
};
constexpr Named kStockNames[41] = {
    {"xiahoudun", "Kirin Fang"}, {"dianwei", "Raging Bull Flail"}, {"simayi", "Oblivion Claws"}, {"zhangliao", "Twin Tigers"},
    {"caocao", "Wrath of Heaven"}, {"zhouyu", "Crimson Inferno"}, {"luxun", "Vermilion Phoenix"}, {"sunshangxiang", "Empress Bow"},
    {"ganning", "Raging Tide"}, {"sunjian", "Savage Tiger"}, {"zhaoyun", "Fierce Dragon"}, {"guanyu", "Blue Moon Dragon"},
    {"zhangfei", "Great Serpent"}, {"zhugeliang", "Peacock Feather"}, {"liubei", "Gold Moon Dragon"}, {"diaochan", "Moon Goddess"},
    {"lubu", "Sky Scorcher"}, {"xuzhu", "Mountain Crusher"}, {"xiahouyuan", "Heavens Conqueror"}, {"xuhuang", "Devastator"},
    {"zhanghe", "Magnificence"}, {"caoren", "Tiger Claw"}, {"caopi", "Ruin"}, {"taishici", "Tempest Trident"},
    {"lumeng", "Glory"}, {"huanggai", "Ocean Cleaver"}, {"zhoutai", "Moonstrike"}, {"lingtong", "Thunder Nimbus"},
    {"sunce", "Overlord Strike"}, {"sunquan", "Emperor's Might"}, {"machao", "Stallion Fury"}, {"huangzhong", "Oracle Blade"},
    {"weiyan", "Doomhowl"}, {"guanping", "Golden Dragon Ji"}, {"pangtong", "Tornado Staff"}, {"dongzhuo", "Tyrant Club"},
    {"yuanshao", "Sword of Heroes"}, {"zhangjiao", "Volcano Staff"}, {"zhenji", "Enchantment"}, {"xiaoqiao", "True Bliss"},
    {"yueying", "Emerald Storm"}};

struct AddedNames {
  const char* key;
  uint32_t group;  // the weapon rows / 3
  const char* names[4];
};
constexpr AddedNames kAddedNames[10] = {
    {"menghuo", 48, {"Earth Shaker", "Storm Shaker", "Bane Shaker", "King of Beasts"}},
    {"orochi", 59, {"Sickle", "Life Drainer", "Spirit Reaper", "Eternal Agony"}},
    {"jiangwei", 60, {"Trident", "Great Trident", "Vapor", "Blink"}},
    {"daqiao", 61, {"Twin Fans", "Violet Fans", "True Beauty", "Qiao Beauty"}},
    {"orochix", 62, {"Sickle", "Life Drainer", "Spirit Reaper", "Eternal Agony"}},
    {"daji", 63, {"Marbles of Chaos", "Globes of Atrophy", "Spheres of Decay", "Orbs of Ruin"}},
    {"kiyomori", 64, {"Malevolence", "Subterfuge", "Iniquity", "Tyranny"}},
    {"wukong", 65, {"Wooden Stick", "Golden Staff", "Nyoi-bo", "Jingu Staff"}},
    {"tadakatsu", 66, {"Great Spear", "Tiger Slayer", "War Trident", "Tonbo-giri"}},
    {"keiji", 67, {"Double Pike", "Snake Tongue", "Ogre Horn", "Divine Mandible"}}};

// Six officers have other names once their PS2 weapon is installed.
struct Ps2Names {
  int officer;
  const wchar_t* model;  // below mods\action\weapon\model
  const char* names[3];
};
constexpr Ps2Names kPs2Names[6] = {
    {20, L"W063_Choukou0.g1m", {"Phoenix Talons", "Dragon's Claws", "White Tiger"}},
    {22, L"W069_Souhi0.g1m", {"Heaven's Blade", "Kingdom's Pride", "Leader of Men"}},
    {23, L"W072_Taishiji0.g1m", {"Wolf Slayer", "Tiger Slayer", "Apollyon"}},
    {27, L"W084_Ryoutou0.g1m", {"Cyclone", "Typhoon", "Hurricane"}},
    {30, L"W093_Bachou0.g1m", {"Ruination", "Storm Breaker", "Mountain Mover"}},
    {40, L"W123_Getsuei0.g1m", {"Jade Crescent", "Sapphire Crescent", "Opal Crescent"}}};

}  // namespace save_edit
