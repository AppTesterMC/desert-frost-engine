	// Private test-only faults after the real reservations are created.
	if (const char *variant = getenv("DUNE_ATOMICS_CASE")) {
		const uint offset = World::kTroopTable + (10 - 1) * World::kTroopSize;
		if (Common::String(variant) == "captured")
			_state.setB(offset + 3, _state.b(offset + 3) | 0x20);
		else if (Common::String(variant) == "stale")
			_state.setW(offset + 4, Location::kTableOffset + 2 * Location::kRecordSize);
		else if (Common::String(variant) == "stalled") {
			// Stage 15 idle observations; the after-pass fixture freezes
			// coordinates for one period without setting a known pause flag.
			stalled[10] = 15;
		} else if (Common::String(variant) == "cross-place") {
			// Simulate stock lost before an arrival and a free atomic elsewhere.
			_state.setB(offset + 3, _state.b(offset + 3) & ~0x40);
			const uint here = Location::kTableOffset + 3 * Location::kRecordSize;
			const uint other = Location::kTableOffset + 4 * Location::kRecordSize;
			_state.setB(here + 25, 3);
			_state.setB(other + 25, _state.b(other + 25) + 1);
		} else if (Common::String(variant) == "shrink-arrive") {
			// Stage all three fetchers at place 3, but retain only one free atomic.
			const uint here = Location::kTableOffset + 3 * Location::kRecordSize;
			for (uint id : {4u, 10u, 15u}) {
				const uint record = World::kTroopTable + (id - 1) * World::kTroopSize;
				_state.setB(record + 3, _state.b(record + 3) & ~0x40);
				_state.setW(record + 4, here);
				_state.setB(record + 1, _state.b(here + 9));
				_state.setB(here + 9, id);
			}
			_state.setB(here + 25, 4);
		}
	}
