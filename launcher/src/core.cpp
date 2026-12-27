// SPDX-License-Identifier: GPL-2.0-or-later
#include "core.h"

#include <shellapi.h>
#include <shlobj.h>
#include <tlhelp32.h>

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <sstream>

// ---- text and files ------------------------------------------------------------------------------------------------------
std::wstring Widen(const std::string& s) {
  if (s.empty()) return {};
  std::wstring w(size_t(MultiByteToWideChar(CP_UTF8, 0, s.data(), int(s.size()), nullptr, 0)), L'\0');
  MultiByteToWideChar(CP_UTF8, 0, s.data(), int(s.size()), w.data(), int(w.size()));
  return w;
}

std::string Narrow(const std::wstring& w) {
  if (w.empty()) return {};
  std::string s(size_t(WideCharToMultiByte(CP_UTF8, 0, w.data(), int(w.size()), nullptr, 0, nullptr, nullptr)), '\0');
  WideCharToMultiByte(CP_UTF8, 0, w.data(), int(w.size()), s.data(), int(s.size()), nullptr, nullptr);
  return s;
}

std::string PathText(const fs::path& p) { return Narrow(p.wstring()); }
fs::path TextPath(const std::string& s) { return fs::path(Widen(s)); }

std::string Trim(std::string s) {
  while (!s.empty() && std::isspace(static_cast<unsigned char>(s.back()))) s.pop_back();
  size_t i = 0;
  while (i < s.size() && std::isspace(static_cast<unsigned char>(s[i]))) ++i;
  return s.substr(i);
}

bool SameWord(const std::string& a, const std::string& b) { return a.size() == b.size() && _stricmp(a.c_str(), b.c_str()) == 0; }

bool ReadFile(const fs::path& p, std::string& out) {
  std::ifstream f(p, std::ios::binary);
  if (!f) return false;
  std::stringstream ss;
  ss << f.rdbuf();
  out = ss.str();
  return true;
}

bool WriteFileAtomic(const fs::path& p, const std::string& text) {
  std::error_code ec;
  fs::create_directories(p.parent_path(), ec);
  fs::path part = p;
  part += L".part";
  {
    std::ofstream f(part, std::ios::binary | std::ios::trunc);
    if (!f) return false;
    f << text;
    f.close();
    if (!f) return false;
  }
  if (MoveFileExW(part.c_str(), p.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) return true;
  DeleteFileW(part.c_str());
  return false;
}

bool Exists(const fs::path& p) {
  std::error_code ec;
  return fs::exists(p, ec);
}

std::string BytesText(uintmax_t bytes) {
  char buf[64];
  if (bytes >= (1ull << 30)) std::snprintf(buf, sizeof buf, "%.1f GB", double(bytes) / double(1ull << 30));
  else if (bytes >= (1ull << 20)) std::snprintf(buf, sizeof buf, "%.0f MB", double(bytes) / double(1ull << 20));
  else if (bytes >= 1024) std::snprintf(buf, sizeof buf, "%.0f KB", double(bytes) / 1024);
  else std::snprintf(buf, sizeof buf, "%llu bytes", static_cast<unsigned long long>(bytes));
  return buf;
}

std::string TimeText(std::time_t t) {
  if (t <= 0) return "";
  std::tm tm{};
  localtime_s(&tm, &t);
  char buf[64];
  std::strftime(buf, sizeof buf, "%Y-%m-%d %H:%M", &tm);
  return buf;
}

std::time_t FileTimeOf(const fs::path& p) {
  WIN32_FILE_ATTRIBUTE_DATA d{};
  if (!GetFileAttributesExW(p.c_str(), GetFileExInfoStandard, &d)) return 0;
  ULARGE_INTEGER u;
  u.LowPart = d.ftLastWriteTime.dwLowDateTime, u.HighPart = d.ftLastWriteTime.dwHighDateTime;
  return std::time_t((u.QuadPart - 116444736000000000ull) / 10000000ull);
}

std::vector<std::string> Tail(const fs::path& p, size_t most) {
  std::ifstream f(p, std::ios::binary | std::ios::ate);
  std::vector<std::string> out;
  if (!f) return out;
  const std::streamoff size = f.tellg(), from = std::max<std::streamoff>(0, size - std::streamoff(most) * 400);
  f.seekg(from);
  std::string line;
  if (from) std::getline(f, line);  // the first is cut off
  while (std::getline(f, line)) {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    out.push_back(line);
  }
  if (out.size() > most) out.erase(out.begin(), out.end() - std::ptrdiff_t(most));
  return out;
}

// ---- JSON ------------------------------------------------------------------------------------------------------------------
const Json* Json::Find(const std::string& key) const {
  for (const auto& [k, v] : o)
    if (k == key) return &v;
  return nullptr;
}

std::string Json::Str(const std::string& key, const std::string& fallback) const {
  const Json* v = Find(key);
  return v && v->type == String ? v->s : fallback;
}

bool Json::Is(const std::string& key, bool fallback) const {
  const Json* v = Find(key);
  return v && v->type == Bool ? v->b : fallback;
}

double Json::Num(const std::string& key, double fallback) const {
  const Json* v = Find(key);
  return v && v->type == Number ? v->n : fallback;
}

std::vector<std::string> Json::List(const std::string& key) const {
  std::vector<std::string> out;
  if (const Json* v = Find(key))
    for (const Json& x : v->a)
      if (x.type == String) out.push_back(x.s);
  return out;
}

Json& Json::Set(const std::string& key, Json value) {
  type = Object;
  for (auto& [k, v] : o)
    if (k == key) return v = std::move(value);
  o.emplace_back(key, std::move(value));
  return o.back().second;
}

Json Json::Of(const std::string& s) {
  Json j;
  j.type = String, j.s = s;
  return j;
}

Json Json::Of(double n) {
  Json j;
  j.type = Number, j.n = n;
  return j;
}
Json Json::Of(bool b) {
  Json j;
  j.type = Bool, j.b = b;
  return j;
}

static std::string Quoted(const std::string& s) {
  std::string out = "\"";
  for (const char c : s) {
    if (c == '"' || c == '\\') out += '\\', out += c;
    else if (c == '\n') out += "\\n";
    else if (static_cast<unsigned char>(c) < 0x20) {
      char buf[8];
      std::snprintf(buf, sizeof buf, "\\u%04x", unsigned(c));
      out += buf;
    } else out += c;
  }
  return out + '"';
}

std::string Json::Dump(int indent) const {
  const std::string in(size_t(indent) + 1, ' '), back(size_t(indent), ' ');
  std::string out;
  switch (type) {
    case Null: return "null";
    case Bool: return b ? "true" : "false";
    case String: return Quoted(s);
    case Number: {
      char buf[40];
      std::snprintf(buf, sizeof buf, "%.15g", n);
      return buf;
    }
    case Array:
      for (const Json& x : a) out += (out.empty() ? "\n" : ",\n") + in + x.Dump(indent + 1);
      return a.empty() ? "[]" : "[" + out + "\n" + back + "]";
    default:
      for (const auto& [k, v] : o) out += (out.empty() ? "\n" : ",\n") + in + Quoted(k) + ": " + v.Dump(indent + 1);
      return o.empty() ? "{}" : "{" + out + "\n" + back + "}";
  }
}

namespace {
struct Parser {
  const std::string& t;
  size_t i = 0;
  std::string error;

  bool Fail(const char* what) {
    if (error.empty()) error = std::string(what) + " at " + std::to_string(i);
    return false;
  }
  void Space() {
    while (i < t.size() && std::strchr(" \t\r\n", t[i])) ++i;
  }
  static void Utf8(std::string& out, unsigned c) {
    if (c < 0x80) out += char(c);
    else if (c < 0x800) out += char(0xC0 | c >> 6), out += char(0x80 | (c & 63));
    else if (c < 0x10000) out += char(0xE0 | c >> 12), out += char(0x80 | (c >> 6 & 63)), out += char(0x80 | (c & 63));
    else out += char(0xF0 | c >> 18), out += char(0x80 | (c >> 12 & 63)), out += char(0x80 | (c >> 6 & 63)), out += char(0x80 | (c & 63));
  }
  bool Hex(unsigned& v) {
    if (i + 4 > t.size()) return false;
    char* end = nullptr;
    const std::string four = t.substr(i, 4);
    v = unsigned(std::strtoul(four.c_str(), &end, 16)), i += 4;
    return end == four.c_str() + 4;
  }
  bool Text(std::string& out) {
    if (i >= t.size() || t[i] != '"') return Fail("a string is missing");
    for (++i; i < t.size();) {
      const char c = t[i++];
      if (c == '"') return true;
      if (c != '\\') {
        out += c;
        continue;
      }
      if (i >= t.size()) break;
      const char e = t[i++];
      if (e == 'u') {
        unsigned v = 0, low = 0;
        if (!Hex(v)) return Fail("bad escape");
        if (v >= 0xD800 && v < 0xDC00 && t.compare(i, 2, "\\u") == 0) {
          i += 2;
          if (!Hex(low)) return Fail("bad escape");
          v = 0x10000 + ((v - 0xD800) << 10) + (low - 0xDC00);
        }
        Utf8(out, v);
      } else if (const char* p = std::strchr("n\nr\rt\tb\bf\f\"\"\\\\//", e)) {
        out += p[1];
      } else return Fail("bad escape");
    }
    return Fail("a string does not end");
  }
  bool Value(Json& v, int depth) {
    if (depth > 60) return Fail("too deep");
    Space();
    if (i >= t.size()) return Fail("the text ends");
    const char c = t[i];
    if (c == '{' || c == '[') {
      const char close = c == '{' ? '}' : ']';
      v.type = c == '{' ? Json::Object : Json::Array;
      ++i, Space();
      if (i < t.size() && t[i] == close) return ++i, true;
      for (;;) {
        std::string key;
        if (c == '{') {
          Space();
          if (!Text(key)) return false;
          Space();
          if (i >= t.size() || t[i++] != ':') return Fail("':' is missing");
        }
        Json item;
        if (!Value(item, depth + 1)) return false;
        if (c == '{') v.o.emplace_back(std::move(key), std::move(item));
        else v.a.push_back(std::move(item));
        Space();
        if (i < t.size() && t[i] == ',') {
          ++i;
          continue;
        }
        if (i < t.size() && t[i] == close) return ++i, true;
        return Fail("',' is missing");
      }
    }
    if (c == '"') return v.type = Json::String, Text(v.s);
    if (t.compare(i, 4, "true") == 0) return v.type = Json::Bool, v.b = true, i += 4, true;
    if (t.compare(i, 5, "false") == 0) return v.type = Json::Bool, i += 5, true;
    if (t.compare(i, 4, "null") == 0) return i += 4, true;
    char* end = nullptr;
    v.type = Json::Number, v.n = std::strtod(t.c_str() + i, &end);
    if (end == t.c_str() + i) return Fail("unknown word");
    return i = size_t(end - t.c_str()), true;
  }
};
}  // namespace

bool ParseJson(const std::string& text, Json& out, std::string* error) {
  Parser p{text};
  if (text.compare(0, 3, "\xEF\xBB\xBF") == 0) p.i = 3;
  out = {};
  bool ok = p.Value(out, 0);
  p.Space();
  if (ok && p.i != text.size()) ok = p.Fail("more text after the end");
  if (!ok && error) *error = p.error;
  return ok;
}

// ---- ini -------------------------------------------------------------------------------------------------------------------
namespace {
struct IniLine {
  size_t start, end, next;  // end: before the line break
};
IniLine LineAt(const std::string& t, size_t at) {
  size_t end = t.find('\n', at);
  const size_t next = end == std::string::npos ? t.size() : end + 1;
  if (end == std::string::npos) end = t.size();
  if (end > at && t[end - 1] == '\r') --end;
  return {at, end, next};
}
// Where the value of section/key is: [from, to). `insert` is where a new line of the section belongs (npos: no such section).
bool Locate(const std::string& t, const std::string& section, const std::string& key, size_t* from, size_t* to, size_t* insert) {
  bool inside = false;
  *insert = std::string::npos;
  for (size_t at = t.compare(0, 3, "\xEF\xBB\xBF") == 0 ? 3 : 0; at < t.size();) {
    const IniLine l = LineAt(t, at);
    const std::string line = Trim(t.substr(l.start, l.end - l.start));
    if (line.size() > 1 && line[0] == '[') {
      if (inside) return false;
      inside = SameWord(Trim(line.substr(1, line.find(']') - 1)), section);
      if (inside) *insert = l.next;
    } else if (inside && !line.empty()) {
      *insert = l.next;
      const size_t eq = t.find('=', l.start);
      if (line[0] != ';' && eq != std::string::npos && eq < l.end && SameWord(Trim(t.substr(l.start, eq - l.start)), key)) {
        *from = eq + 1, *to = l.end;
        return true;
      }
    }
    at = l.next;
  }
  return false;
}
}  // namespace

void Ini::Load(const fs::path& p) {
  path = p, text.clear();
  time = FileTimeOf(p);
  ReadFile(p, text);
}

void Ini::Refresh() {
  if (!path.empty() && FileTimeOf(path) != time) Load(path);
}

std::string Ini::Get(const std::string& section, const std::string& key, const std::string& fallback) const {
  size_t from, to, insert;
  if (!Locate(text, section, key, &from, &to, &insert)) return fallback;
  const std::string v = Trim(text.substr(from, to - from));
  return v.empty() ? fallback : v;
}

bool Ini::Set(const std::string& section, const std::string& key, const std::string& value, std::string* error) {
  Load(path);  // what is on the disk now is what gets changed
  if (text.compare(0, 2, "\xFF\xFE") == 0) return *error = "dw6overhaul.ini is stored as UTF-16; save it as plain text first", false;
  std::string t = text;
  const std::string eol = t.empty() || t.find("\r\n") != std::string::npos ? "\r\n" : "\n";
  size_t from, to, insert;
  if (Locate(t, section, key, &from, &to, &insert)) {
    if (Trim(t.substr(from, to - from)) == value) return true;
    t.replace(from, to - from, value);
  } else {
    if (insert == std::string::npos) {
      if (!t.empty() && t.back() != '\n') t += eol;
      t += "[" + section + "]" + eol;
      insert = t.size();
    }
    if (insert && t[insert - 1] != '\n') t.insert(insert, eol), insert += eol.size();
    t.insert(insert, key + "=" + value + eol);
  }
  if (!WriteFileAtomic(path, t)) return *error = "dw6overhaul.ini could not be written (is it write-protected?)", false;
  Load(path);
  return true;
}

// ---- processes -----------------------------------------------------------------------------------------------------------
std::wstring CommandLine(const std::vector<std::wstring>& args) {
  std::wstring out;
  for (const std::wstring& a : args) {
    if (!out.empty()) out += L' ';
    if (!a.empty() && a.find_first_of(L" \t\"") == std::wstring::npos) {
      out += a;
      continue;
    }
    out += L'"';
    size_t slashes = 0;
    for (const wchar_t c : a) {
      if (c == L'\\') {
        ++slashes;
        continue;
      }
      out.append(c == L'"' ? slashes * 2 + 1 : slashes, L'\\');
      slashes = 0, out += c;
    }
    out.append(slashes * 2, L'\\');
    out += L'"';
  }
  return out;
}

static std::string WindowsError(DWORD code) {
  wchar_t* text = nullptr;
  FormatMessageW(FORMAT_MESSAGE_ALLOCATE_BUFFER | FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS, nullptr, code, 0,
                 reinterpret_cast<wchar_t*>(&text), 0, nullptr);
  const std::string out = text ? Trim(Narrow(text)) : "error " + std::to_string(code);
  LocalFree(text);
  return out;
}

bool Control::Send(const std::string& line) {
  std::lock_guard hold(lock);
  const std::string text = line + "\n";
  DWORD done = 0;
  return pipe && WriteFile(pipe, text.data(), DWORD(text.size()), &done, nullptr) && done == text.size();
}

int RunLines(const std::vector<std::wstring>& args, const fs::path& folder, const LineSink& sink, std::string* error, Control* control) {
  SECURITY_ATTRIBUTES sa{sizeof sa, nullptr, TRUE};
  HANDLE read = nullptr, write = nullptr;
  if (!CreatePipe(&read, &write, &sa, 0)) return -1;
  SetHandleInformation(read, HANDLE_FLAG_INHERIT, 0);
  HANDLE null = nullptr, input = nullptr;
  if (control) {
    if (!CreatePipe(&null, &input, &sa, 0)) return CloseHandle(read), CloseHandle(write), -1;
    SetHandleInformation(input, HANDLE_FLAG_INHERIT, 0);
  } else {
    null = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, nullptr);
  }
  // Only these two handles go to the child.
  HANDLE give[2] = {write, null};
  SIZE_T size = 0;
  InitializeProcThreadAttributeList(nullptr, 1, 0, &size);
  std::vector<char> room(size);
  auto* list = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(room.data());
  InitializeProcThreadAttributeList(list, 1, 0, &size);
  UpdateProcThreadAttribute(list, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, give, sizeof give, nullptr, nullptr);
  STARTUPINFOEXW si{};
  si.StartupInfo.cb = sizeof si;
  si.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
  si.StartupInfo.hStdInput = null, si.StartupInfo.hStdOutput = write, si.StartupInfo.hStdError = write;
  si.lpAttributeList = list;
  PROCESS_INFORMATION pi{};
  std::wstring line = CommandLine(args);
  const BOOL ok = CreateProcessW(nullptr, line.data(), nullptr, nullptr, TRUE,
                                 CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT |
                                     (GetPriorityClass(GetCurrentProcess()) == IDLE_PRIORITY_CLASS ? 0 : BELOW_NORMAL_PRIORITY_CLASS), nullptr,
                                 folder.empty() ? nullptr : folder.c_str(), &si.StartupInfo, &pi);
  const DWORD code = GetLastError();
  DeleteProcThreadAttributeList(list);
  CloseHandle(write), CloseHandle(null);
  if (!ok) {
    CloseHandle(read);
    if (input) CloseHandle(input);
    if (error) *error = WindowsError(code);
    return -1;
  }
  if (control) {
    std::lock_guard hold(control->lock);
    control->pipe = input;
  }
  std::string rest;
  char buf[4096];
  DWORD got = 0;
  while (::ReadFile(read, buf, sizeof buf, &got, nullptr) && got) {
    rest.append(buf, got);
    for (size_t at; (at = rest.find('\n')) != std::string::npos; rest.erase(0, at + 1)) {
      std::string one = rest.substr(0, at);
      if (!one.empty() && one.back() == '\r') one.pop_back();
      sink(one);
    }
  }
  if (!rest.empty()) sink(rest);
  CloseHandle(read);
  if (control) {
    std::lock_guard hold(control->lock);
    CloseHandle(input);
    control->pipe = nullptr;
  }
  WaitForSingleObject(pi.hProcess, INFINITE);
  DWORD exit = 0;
  GetExitCodeProcess(pi.hProcess, &exit);
  CloseHandle(pi.hThread), CloseHandle(pi.hProcess);
  return int(exit);
}

bool ProcessRunning(const wchar_t* image) {
  HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
  if (snap == INVALID_HANDLE_VALUE) return false;
  PROCESSENTRY32W e{};
  e.dwSize = sizeof e;
  bool found = false;
  for (BOOL more = Process32FirstW(snap, &e); more && !found; more = Process32NextW(snap, &e)) found = _wcsicmp(e.szExeFile, image) == 0;
  CloseHandle(snap);
  return found;
}

bool StartGame(const fs::path& game, bool dry, const LineSink& log, std::string* error) {
  const fs::path exe = game / L"DW6_WIN.exe";
  if (!Exists(exe)) return *error = "DW6_WIN.exe is not in the game folder", false;
  std::wstring line = CommandLine({exe.wstring()});
  log("start: " + Narrow(line));
  log("  working directory: " + PathText(game));
  log("  priority: normal");
  if (dry) return log("  dry run: the game was not started"), true;
  STARTUPINFOW si{};
  si.cb = sizeof si;
  PROCESS_INFORMATION pi{};
  // The class is named: a program that runs below normal passes that on to its children otherwise.
  if (CreateProcessW(exe.c_str(), line.data(), nullptr, nullptr, FALSE, NORMAL_PRIORITY_CLASS, nullptr, game.c_str(), &si, &pi)) {
    log("  started, process " + std::to_string(pi.dwProcessId));
    CloseHandle(pi.hThread), CloseHandle(pi.hProcess);
    return true;
  }
  const DWORD code = GetLastError();
  if (code == ERROR_ELEVATION_REQUIRED) {  // "run as administrator" is set for the game: Windows has to ask
    SHELLEXECUTEINFOW info{};
    info.cbSize = sizeof info;
    info.lpVerb = L"open", info.lpFile = exe.c_str(), info.lpDirectory = game.c_str(), info.nShow = SW_SHOWNORMAL;
    if (ShellExecuteExW(&info)) return log("  started as administrator"), true;
  }
  return *error = WindowsError(code), false;
}

// ---- folders -------------------------------------------------------------------------------------------------------------
static fs::path Known(REFKNOWNFOLDERID id) {
  wchar_t* p = nullptr;
  fs::path out;
  if (SUCCEEDED(SHGetKnownFolderPath(id, 0, nullptr, &p))) out = p;
  CoTaskMemFree(p);
  return out;
}

fs::path WindowsFonts() { return Known(FOLDERID_Fonts); }

Folders FindFolders() {
  Folders f;
  wchar_t buf[2048];
  GetModuleFileNameW(nullptr, buf, 2048);
  f.exe = buf;
  for (fs::path p = f.exe.parent_path(); f.root.empty(); p = p.parent_path()) {
    if (Exists(p / L"tools" / L"manager" / L"dw6manager.py")) f.root = p;
    if (p == p.parent_path()) break;
  }
  f.data = f.root.empty() ? f.exe.parent_path() : f.root;
  const fs::path koei = Known(FOLDERID_Documents) / L"KOEI" / L"Dynasty Warriors 6";
  f.saves = koei / L"Savedata", f.backups = koei / L"Savedata backups";
  return f;
}

std::vector<std::wstring> FindPython(const fs::path& root) {
  if (const fs::path own = root / L"python" / L"python.exe"; Exists(own)) return {own.wstring()};
  wchar_t buf[2048];
  // Windows puts a "python.exe" that only opens the Store on the PATH.
  if (SearchPathW(nullptr, L"python.exe", nullptr, 2048, buf, nullptr) && !std::wcsstr(buf, L"WindowsApps")) return {buf};
  if (SearchPathW(nullptr, L"py.exe", nullptr, 2048, buf, nullptr)) return {buf, L"-3"};
  std::error_code ec;
  std::vector<fs::path> found;
  for (fs::directory_iterator it(Known(FOLDERID_LocalAppData) / L"Programs" / L"Python", ec), end; !ec && it != end; it.increment(ec))
    if (Exists(it->path() / L"python.exe")) found.push_back(it->path() / L"python.exe");
  if (found.empty()) return {};
  return {std::max_element(found.begin(), found.end())->wstring()};
}

// ---- saves ---------------------------------------------------------------------------------------------------------------
// The files belong together: the added officers, the PS2 progress and the outfits are kept apart from the game's own save.
const char* const kSaveFiles[5] = {"save.dat", "save_ps2.dat", "save_guests.dat", "save_guests2.dat", "save_outfits.dat"};

std::vector<SaveFile> SavesIn(const fs::path& folder) {
  std::vector<SaveFile> out;
  for (const char* name : kSaveFiles) {
    std::error_code ec;
    SaveFile f{name};
    f.there = fs::is_regular_file(folder / name, ec);
    if (f.there) f.bytes = fs::file_size(folder / name, ec), f.time = FileTimeOf(folder / name);
    out.push_back(f);
  }
  return out;
}

std::vector<Backup> Backups(const fs::path& folder) {
  std::vector<Backup> out;
  std::error_code ec;
  for (fs::directory_iterator it(folder, ec), end; !ec && it != end; it.increment(ec)) {
    std::string text;
    Json j;
    if (!ReadFile(it->path() / L"backup.json", text) || !ParseJson(text, j)) continue;
    out.push_back({it->path(), j.Str("made"), j.Str("note"), !j.Str("kind").empty(), SavesIn(it->path())});
  }
  std::sort(out.begin(), out.end(), [](const Backup& a, const Backup& b) { return a.folder.filename() > b.folder.filename(); });
  return out;
}

static bool SameFile(const fs::path& a, const fs::path& b) {
  std::string p, q;
  return ReadFile(a, p) && ReadFile(b, q) && p == q;
}

bool BackUpSaves(const Folders& f, const std::string& note, const std::string& kind, std::string* message, fs::path* made) {
  const std::vector<SaveFile> now = SavesIn(f.saves);
  if (std::none_of(now.begin(), now.end(), [](const SaveFile& s) { return s.there; }))
    return *message = "There are no saves yet.", false;
  std::time_t t = std::time(nullptr);
  std::tm tm{};
  localtime_s(&tm, &t);
  char stamp[64];
  std::strftime(stamp, sizeof stamp, "%Y-%m-%d %H-%M-%S", &tm);
  fs::path folder = f.backups / stamp;
  for (int n = 2; Exists(folder); ++n) folder = f.backups / (std::string(stamp) + " " + std::to_string(n));
  std::error_code ec;
  fs::create_directories(folder, ec);
  Json j;
  j.Set("made", Json::Of(TimeText(t))), j.Set("note", Json::Of(note)), j.Set("kind", Json::Of(kind));
  int count = 0;
  for (const SaveFile& s : now) {
    if (!s.there) continue;
    if (!CopyFileW((f.saves / s.name).c_str(), (folder / s.name).c_str(), TRUE) || !SameFile(f.saves / s.name, folder / s.name))
      return *message = "The backup failed at " + s.name + ". Nothing was changed.", false;
    ++count;
  }
  if (!WriteFileAtomic(folder / L"backup.json", j.Dump() + "\n")) return *message = "The backup could not be written.", false;
  *message = "Backup made: " + std::to_string(count) + " files, " + TimeText(t) + ".";
  if (made) *made = folder;
  return true;
}

bool RestoreSaves(const Folders& f, const Backup& b, std::string* message) {
  if (std::none_of(b.files.begin(), b.files.end(), [](const SaveFile& s) { return s.there; })) return *message = "This backup is empty.", false;
  const std::vector<SaveFile> now = SavesIn(f.saves);
  std::string text;
  if (std::any_of(now.begin(), now.end(), [](const SaveFile& s) { return s.there; }) &&
      !BackUpSaves(f, "before going back to " + b.made, "before-restore", &text))
    return *message = text, false;
  // All new files are written next to the old ones first; only then do they take their places.
  std::error_code ec;
  fs::create_directories(f.saves, ec);
  const auto fresh = [&](const SaveFile& s) { return f.saves / (s.name + ".new"); };
  for (const SaveFile& s : b.files)
    if (s.there && (!CopyFileW((b.folder / s.name).c_str(), fresh(s).c_str(), FALSE) || !SameFile(b.folder / s.name, fresh(s)))) {
      for (const SaveFile& x : b.files) DeleteFileW(fresh(x).c_str());
      return *message = "Could not copy " + s.name + ". Your saves were not changed.", false;
    }
  for (const SaveFile& s : b.files) {
    const bool ok = s.there ? MoveFileExW(fresh(s).c_str(), (f.saves / s.name).c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != 0
                            : !Exists(f.saves / s.name) || DeleteFileW((f.saves / s.name).c_str()) != 0;
    if (!ok) return *message = "Could not replace " + s.name + ". Restore the newest backup in the list to undo this.", false;
  }
  *message = "Your saves are as they were on " + b.made + ". What you had until now is in a new backup.";
  return true;
}

int PruneBackups(const fs::path& folder, size_t most) {
  int gone = 0;
  size_t kept = 0;
  for (const Backup& b : Backups(folder)) {  // newest first
    if (!b.automatic || ++kept <= most) continue;
    for (const char* name : kSaveFiles) DeleteFileW((b.folder / name).c_str());
    DeleteFileW((b.folder / L"backup.json").c_str());
    gone += RemoveDirectoryW(b.folder.c_str()) != 0;  // a folder with anything else in it stays
  }
  return gone;
}

bool SavesChangedSince(const Folders& f, const std::vector<Backup>& list) {
  if (list.empty()) return true;
  for (const SaveFile& s : list.front().files)
    if (s.there != Exists(f.saves / s.name) || (s.there && !SameFile(f.saves / s.name, list.front().folder / s.name))) return true;
  return false;
}
