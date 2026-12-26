#pragma once

#include "kf_common.h"

#include <cstdint>
#include <map>
#include <optional>
#include <utility>
#include <vector>

namespace kf {

// Reassembly state for application-level datagram fragmentation.
class DatagramReassembler
{
  public:
    struct CompletedFrame
    {
        uint64_t group_id = 0;
        uint64_t frame_object_id = 0;
        uint64_t subgroup_id = 0;
        uint8_t flags = 0;
        int priority = -1;
        int ttl = -1;
        std::vector<uint8_t> payload;
    };

    // Add one fragment. Returns a completed frame when the last missing
    // fragment arrived; `dropped` is incremented for invalid/conflicting input.
    std::optional<CompletedFrame> add(const datagram::FragmentHeader& fh,
                                      uint64_t subgroup_id,
                                      int priority,
                                      int ttl,
                                      const uint8_t* data,
                                      size_t len,
                                      uint64_t ts_ns,
                                      size_t& dropped)
    {
        if (fh.frag_count == 0 || fh.frag_count > 4096 || fh.frag_index >= fh.frag_count ||
            fh.total_size > 64u * 1024u * 1024u || len > fh.total_size) {
            ++dropped;
            return std::nullopt;
        }
        const auto key = std::make_pair(fh.group_id, fh.frame_object_id);
        auto& pf = pending_[key];
        if (pf.frags.empty()) {
            pf.frag_count = fh.frag_count;
            pf.total_size = fh.total_size;
            pf.flags = fh.flags;
            pf.subgroup_id = subgroup_id;
            pf.priority = priority;
            pf.ttl = ttl;
            pf.frags.resize(fh.frag_count);
            pf.have.assign(fh.frag_count, 0);
            pf.first_ns = ts_ns;
        }
        if (pf.frag_count != fh.frag_count || pf.total_size != fh.total_size) {
            ++dropped;
            pending_.erase(key);
            return std::nullopt;
        }
        pf.last_ns = ts_ns;
        if (!pf.have[fh.frag_index]) {
            pf.frags[fh.frag_index].assign(data, data + len);
            pf.have[fh.frag_index] = 1;
            ++pf.got;
        }
        if (pf.got != pf.frag_count) {
            return std::nullopt;
        }

        CompletedFrame out;
        out.group_id = fh.group_id;
        out.frame_object_id = fh.frame_object_id;
        out.subgroup_id = pf.subgroup_id;
        out.flags = pf.flags;
        out.priority = pf.priority;
        out.ttl = pf.ttl;
        out.payload.reserve(pf.total_size);
        for (const auto& part : pf.frags) {
            out.payload.insert(out.payload.end(), part.begin(), part.end());
        }
        if (out.payload.size() > pf.total_size) {
            out.payload.resize(pf.total_size);
        }
        pending_.erase(key);
        return out;
    }

    // Drop incomplete frames whose last fragment is older than `timeout_ns`.
    // Returns the number of dropped frames.
    size_t expire(uint64_t now_ns, uint64_t timeout_ns)
    {
        size_t dropped = 0;
        for (auto it = pending_.begin(); it != pending_.end();) {
            if (now_ns > it->second.last_ns + timeout_ns) {
                ++dropped;
                it = pending_.erase(it);
            } else {
                ++it;
            }
        }
        return dropped;
    }

    size_t pending_count() const { return pending_.size(); }

  private:
    struct PendingFrame
    {
        uint32_t frag_count = 0;
        uint32_t total_size = 0;
        uint8_t flags = 0;
        uint64_t subgroup_id = 0;
        int priority = -1;
        int ttl = -1;
        uint32_t got = 0;
        uint64_t first_ns = 0;
        uint64_t last_ns = 0;
        std::vector<std::vector<uint8_t>> frags;
        std::vector<uint8_t> have;
    };

    std::map<std::pair<uint64_t, uint64_t>, PendingFrame> pending_;
};

}  // namespace kf
