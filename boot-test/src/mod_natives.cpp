// RedemptionRecomp - Native bridge for the mod menu.

#include "mod_natives.h"

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/result.h>

#include <mutex>
#include <unordered_map>
#include <utility>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

namespace mod_natives {
namespace {

constexpr rex::u32 kNeededHashes[] = {
    kGetPlayerActor,
    kSetPlayerCurrentHonor,
    kSetPlayerCurrentNotoriety,
    kUiSetMoney,
    kPrintMoney,
    kSetActorHealth,
    kGetActorHealth,
    kGetActorMaxHealth,
    kSetActorInvulnerability,
    kSetActorUnkillable,
    kSetInfiniteDeadeye,
    kSetPlayerDeadeyePoints,
    kGiveWeaponToActor,
    kGetActorsHorse,
    kSetActorsHorse,
    kGetMostRecentMount,
    kGetMount,
    kHorseSetCurrFreshness,
    kHorseGetCurrFreshness,
    kHorseSetInfiniteFreshnessCheat,
    kGetAmbientLayout,
    kGetPosition,
    kCreateActorInLayout,
};
constexpr int kNeededCount = static_cast<int>(std::size(kNeededHashes));

// The native registration table is allocated in the title heap. In the tested
// TU9 build its entries sit around 0xBCDE0000. Scan a small window there first;
// fall back to all readable guest memory when a handler is still missing.
constexpr rex::u32 kFastScanStart = 0xBCD80000;
constexpr rex::u32 kFastScanLength = 0x00100000;
constexpr rex::u32 kCodeStart = 0x82000000;
constexpr rex::u32 kCodeEnd = 0x83330000;

constexpr rex::u32 kStatCount = 696;
constexpr rex::u32 kScratchSize = 0x1000;
constexpr rex::u32 kCtxOffset = 0x000;
constexpr rex::u32 kRetOffset = 0x100;
constexpr rex::u32 kOutOffset = 0x180;
constexpr rex::u32 kArgsOffset = 0x200;
constexpr rex::u32 kEmptyStringOffset = 0x300;
constexpr std::size_t kMaxArgs = 16;

struct Shared {
  std::atomic<rex::u8*> guest_base{nullptr};
  std::atomic<int> found{0};
  std::atomic<bool> scanned{false};
  std::atomic<bool> scratch_ready{false};
  std::atomic<rex::u32> stats_base{0};
  std::atomic<rex::u32> stats_meta{0};
  std::mutex queue_mutex;
  std::vector<Action> queue;
  std::atomic<std::size_t> pending{0};
};

Shared& State() {
  static Shared state;
  return state;
}

rex::u8* GuestBase() {
  rex::u8* base = State().guest_base.load(std::memory_order_acquire);
  if (base == nullptr) {
    auto* runtime = REX_RUNTIME();
    if (runtime != nullptr) {
      base = runtime->GetGuestMemory().GetView().GetVirtualMembase();
    }
  }
  return base;
}

void WriteBe32(rex::u8* p, rex::u32 value) {
  p[0] = static_cast<rex::u8>(value >> 24);
  p[1] = static_cast<rex::u8>(value >> 16);
  p[2] = static_cast<rex::u8>(value >> 8);
  p[3] = static_cast<rex::u8>(value);
}

rex::u32 ReadBe32(const rex::u8* p) {
  return (static_cast<rex::u32>(p[0]) << 24) |
         (static_cast<rex::u32>(p[1]) << 16) |
         (static_cast<rex::u32>(p[2]) << 8) |
         static_cast<rex::u32>(p[3]);
}

bool IsNeededHash(rex::u32 hash) {
  for (rex::u32 needed : kNeededHashes) {
    if (needed == hash) return true;
  }
  return false;
}

bool LooksLikeHandler(rex::u32 address) {
  return address >= kCodeStart && address < kCodeEnd;
}

std::unordered_map<rex::u32, rex::u32>& Handlers() {
  static std::unordered_map<rex::u32, rex::u32> handlers;
  return handlers;
}

void ScanBuffer(const rex::u8* data, std::size_t size,
                std::unordered_map<rex::u32, rex::u32>& handlers,
                int& found) {
  if (data == nullptr || size < 8) return;
  const std::size_t limit = size - 7;
  for (std::size_t i = 0; i < limit; i += 4) {
    const rex::u32 hash = ReadBe32(data + i);
    if (hash == 0) continue;
    const rex::u32 handler = ReadBe32(data + i + 4);
    if (!LooksLikeHandler(handler)) continue;
    if (!IsNeededHash(hash)) continue;
    if (handlers.emplace(hash, handler).second) {
      ++found;
      if (found >= kNeededCount) return;
    }
  }
}

void ScanNativeTable(rex::kernel::TitleRuntime* runtime, rex::u8* base) {
  Shared& state = State();
  if (state.scanned.load(std::memory_order_acquire)) return;
  state.scanned.store(true, std::memory_order_release);

  auto& handlers = Handlers();
  handlers.clear();
  int found = 0;

  if (runtime != nullptr) {
    auto& memory = runtime->GetGuestMemory();
    auto span = memory.GetReadOnlySpan(kFastScanStart, kFastScanLength);
    if (span) {
      ScanBuffer(reinterpret_cast<const rex::u8*>(span->data()), span->size(),
                 handlers, found);
    }
  }

#ifdef _WIN32
  if (found < kNeededCount) {
    rex::u8* host_base = base;
    if (runtime != nullptr) {
      host_base = runtime->GetGuestMemory().GetView().GetVirtualMembase();
    }
    if (host_base != nullptr) {
      rex::u64 addr = 0;
      while (addr < 0xE0000000ull && found < kNeededCount) {
        MEMORY_BASIC_INFORMATION mbi{};
        if (VirtualQuery(host_base + addr, &mbi, sizeof(mbi)) == 0) {
          addr += 0x10000;
          continue;
        }
        rex::u64 region_base = static_cast<rex::u8*>(mbi.BaseAddress) - host_base;
        if (region_base < addr) region_base = addr;
        rex::u64 region_end = region_base + mbi.RegionSize;
        const DWORD prot = mbi.Protect & 0xFF;
        const bool readable =
            mbi.State == MEM_COMMIT && !(mbi.Protect & PAGE_GUARD) &&
            (prot == PAGE_READONLY || prot == PAGE_READWRITE || prot == PAGE_WRITECOPY ||
             prot == PAGE_EXECUTE_READ || prot == PAGE_EXECUTE_READWRITE ||
             prot == PAGE_EXECUTE_WRITECOPY);
        if (readable && region_base < 0xE0000000ull && mbi.RegionSize >= 8) {
          const rex::u64 clamped_end =
              region_end > 0xE0000000ull ? 0xE0000000ull : region_end;
          ScanBuffer(host_base + region_base,
                     static_cast<std::size_t>(clamped_end - region_base), handlers,
                     found);
        }
        if (region_end <= addr) break;
        addr = region_end;
      }
    }
  }
#else
  (void)base;
#endif

  state.found.store(found, std::memory_order_release);
  REXLOG_INFO("ModMenu: resolved {}/{} native handlers", found, kNeededCount);
}

bool EnsureScratch(rex::kernel::TitleRuntime* runtime, rex::u32& scratch_addr,
                   rex::u8*& scratch_host) {
  static rex::kernel::TitleRuntime* cached_runtime = nullptr;
  static rex::u32 cached_addr = 0;
  static rex::u8* cached_host = nullptr;
  if (runtime == nullptr) return false;
  if (runtime == cached_runtime && cached_host != nullptr) {
    scratch_addr = cached_addr;
    scratch_host = cached_host;
    return true;
  }
  auto& memory = runtime->GetGuestMemory();
  auto alloc = memory.Allocate(kScratchSize, 0x1000, rex::kernel::GuestProtect::kReadWrite,
                               rex::kernel::GuestHeap::kSystem);
  if (!alloc) return false;
  auto span = memory.GetWritableSpan(*alloc, kScratchSize);
  if (!span) {
    (void)memory.Free(*alloc);
    return false;
  }
  cached_runtime = runtime;
  cached_addr = *alloc;
  cached_host = reinterpret_cast<rex::u8*>(span->data());
  scratch_addr = cached_addr;
  scratch_host = cached_host;
  State().scratch_ready.store(true, std::memory_order_release);
  REXLOG_INFO("ModMenu: native scratch page at guest 0x{:08X}", cached_addr);
  return true;
}

}  // namespace

void SetGuestBase(rex::u8* base) { State().guest_base.store(base, std::memory_order_release); }

rex::u32 NativeInvoker::FindHandler(rex::u32 hash) const {
  auto& handlers = Handlers();
  auto it = handlers.find(hash);
  if (it != handlers.end()) return it->second;
  if (!State().scanned.load(std::memory_order_acquire)) {
    ScanNativeTable(runtime_, base_);
    it = handlers.find(hash);
    if (it != handlers.end()) return it->second;
  }
  return 0;
}

NativeInvoker::NativeInvoker(PPCContext& ctx, rex::u8* base,
                             rex::kernel::TitleRuntime* runtime,
                             rex::u32 scratch_addr, rex::u8* scratch_host)
    : ctx_(ctx),
      base_(base),
      runtime_(runtime),
      scratch_addr_(scratch_addr),
      scratch_host_(scratch_host),
      valid_(runtime != nullptr && base != nullptr && scratch_addr != 0 &&
             scratch_host != nullptr) {}

bool NativeInvoker::CallInternal(rex::u32 hash, const rex::u32* args,
                                 std::size_t count, rex::u32* ret_out) const {
  if (!valid_ || count > kMaxArgs) return false;
  const rex::u32 handler = FindHandler(hash);
  if (handler == 0) return false;
  auto function = runtime_->FindFunction(handler);
  if (!function) return false;

  // Keep the context, return slot, output slot, args and empty string clear.
  std::memset(scratch_host_ + kCtxOffset, 0, kEmptyStringOffset + 16);
  WriteBe32(scratch_host_ + kCtxOffset + 0, scratch_addr_ + kRetOffset);
  WriteBe32(scratch_host_ + kCtxOffset + 4, static_cast<rex::u32>(count));
  WriteBe32(scratch_host_ + kCtxOffset + 8, scratch_addr_ + kArgsOffset);
  for (std::size_t i = 0; i < count; ++i) {
    WriteBe32(scratch_host_ + kArgsOffset + i * 4, args[i]);
  }

  rex::ppc::Call<void>(ctx_, base_, **function, scratch_addr_ + kCtxOffset);
  const rex::u32 ret = ReadBe32(scratch_host_ + kRetOffset);
  if (ret_out != nullptr) *ret_out = ret;
  return true;
}

bool NativeInvoker::Invoke(rex::u32 hash, std::initializer_list<rex::u32> args) const {
  if (args.size() > kMaxArgs) return false;
  return CallInternal(hash, args.begin(), args.size(), nullptr);
}

bool NativeInvoker::InvokeU32(rex::u32 hash, std::initializer_list<rex::u32> args,
                              rex::u32& out) const {
  if (args.size() > kMaxArgs) return false;
  rex::u32 value = 0;
  if (!CallInternal(hash, args.begin(), args.size(), &value)) return false;
  out = value;
  return true;
}

bool NativeInvoker::InvokeFloat(rex::u32 hash, std::initializer_list<rex::u32> args,
                                float& out) const {
  rex::u32 bits = 0;
  if (!InvokeU32(hash, args, bits)) return false;
  std::memcpy(&out, &bits, sizeof(out));
  return true;
}

rex::u32 NativeInvoker::ScratchAddress(rex::u32 offset) const {
  return valid_ ? scratch_addr_ + offset : 0;
}

float NativeInvoker::ReadScratchFloat(rex::u32 offset) const {
  if (!valid_ || offset + 4 > kScratchSize) return 0.0f;
  const rex::u32 bits = ReadBe32(scratch_host_ + offset);
  float value = 0.0f;
  std::memcpy(&value, &bits, sizeof(value));
  return value;
}

rex::u32 NativeInvoker::EmptyString() const {
  return valid_ ? scratch_addr_ + kEmptyStringOffset : 0;
}

rex::u32 NativeInvoker::WriteString(rex::u32 offset, const char* text) const {
  if (!valid_ || text == nullptr) return 0;
  const std::size_t length = std::strlen(text);
  if (offset >= kScratchSize || length + 1 > kScratchSize - offset) return 0;
  std::memcpy(scratch_host_ + offset, text, length + 1);
  return scratch_addr_ + offset;
}

void CaptureStatsFromNativeContext(rex::u32 native_ctx) {
  Shared& state = State();
  if (native_ctx == 0 || state.stats_base.load(std::memory_order_acquire) != 0) {
    return;
  }
  rex::u8* base = GuestBase();
  if (base == nullptr) return;

  // The native call context has the argument array pointer at offset 8. Each
  // argument is a 32-bit slot.
  const rex::u32 args = ReadBe32(base + native_ctx + 8);
  if (args == 0) return;
  const rex::u32 stats = ReadBe32(base + args + 0);
  const rex::u32 meta = ReadBe32(base + args + 4);
  const rex::u32 value_size = ReadBe32(base + args + 8);
  const rex::u32 count = ReadBe32(base + args + 16);
  if (stats == 0 || meta == 0 || value_size != 4 || count != kStatCount) {
    REXLOG_WARN("ModMenu: unexpected stat registration args ({}, {})", value_size,
                count);
    return;
  }

  state.stats_meta.store(meta, std::memory_order_release);
  state.stats_base.store(stats, std::memory_order_release);
  REXLOG_INFO("ModMenu: stat array captured at guest 0x{:08X} ({} stats)", stats,
              count);
}

rex::u32 StatsMeta() { return State().stats_meta.load(std::memory_order_acquire); }

bool ReadMoneyStat(float& out) {
  const rex::u32 stats = State().stats_base.load(std::memory_order_acquire);
  auto* runtime = REX_RUNTIME();
  if (stats == 0 || runtime == nullptr) return false;
  auto span = runtime->GetGuestMemory().GetReadOnlySpan(stats, 4);
  if (!span) return false;
  const rex::u32 bits = ReadBe32(reinterpret_cast<const rex::u8*>(span->data()));
  std::memcpy(&out, &bits, sizeof(out));
  return true;
}

bool WriteMoneyStat(float value) {
  const rex::u32 stats = State().stats_base.load(std::memory_order_acquire);
  auto* runtime = REX_RUNTIME();
  if (stats == 0 || runtime == nullptr) return false;
  auto span = runtime->GetGuestMemory().GetWritableSpan(stats, 4);
  if (!span) return false;
  rex::u32 bits = 0;
  std::memcpy(&bits, &value, sizeof(bits));
  WriteBe32(reinterpret_cast<rex::u8*>(span->data()), bits);
  return true;
}

void QueueAction(Action action) {
  Shared& state = State();
  {
    std::lock_guard<std::mutex> lock(state.queue_mutex);
    state.queue.push_back(std::move(action));
    state.pending.fetch_add(1, std::memory_order_release);
  }
}

void PumpGuestActions(PPCContext& ctx) {
  Shared& state = State();
  if (state.pending.load(std::memory_order_acquire) == 0) return;

  thread_local bool active = false;
  if (active) return;
  active = true;

  auto* runtime = REX_RUNTIME();
  rex::u8* base = GuestBase();

  std::vector<Action> actions;
  {
    std::lock_guard<std::mutex> lock(state.queue_mutex);
    actions.swap(state.queue);
    state.pending.store(0, std::memory_order_release);
  }

  rex::u32 scratch_addr = 0;
  rex::u8* scratch_host = nullptr;
  const bool scratch_ok = EnsureScratch(runtime, scratch_addr, scratch_host);
  NativeInvoker invoker(ctx, base, runtime, scratch_addr, scratch_host);
  (void)scratch_ok;

  for (auto& action : actions) {
    if (!action) continue;
    action(invoker);
  }
  active = false;
}

BridgeStatus GetBridgeStatus() {
  Shared& state = State();
  BridgeStatus status;
  status.found = state.found.load(std::memory_order_acquire);
  status.total = kNeededCount;
  status.scanned = state.scanned.load(std::memory_order_acquire);
  status.scratch_ready = state.scratch_ready.load(std::memory_order_acquire);
  status.pending = state.pending.load(std::memory_order_acquire);
  return status;
}

}  // namespace mod_natives
