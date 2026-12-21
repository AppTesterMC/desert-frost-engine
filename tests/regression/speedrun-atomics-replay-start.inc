	// Private deterministic probe: restore an observed engine checkpoint.
	if (const char *snapshot = getenv("DUNE_ATOMICS_REPLAY")) {
		FILE *input = fopen(snapshot, "rb");
		byte seed[sizeof(_state.vars)];
		if (!input || fread(seed, 1, sizeof(seed), input) != sizeof(seed))
			exit(41);
		fclose(input);
		memcpy(_state.vars, seed, sizeof(seed));
		showRoom(_world.room());
		memcpy(_state.vars, seed, sizeof(seed));
		const char *variant = getenv("DUNE_ATOMICS_CASE");
		if (variant && (Common::String(variant) == "return-initial-moving" ||
				Common::String(variant) == "return-initial-captured")) {
			// Synthetic starting state: an already-moving atomic carrier,
			// whose destination becomes unsafe before planning starts.
			for (uint id = 1; id <= World::kTroops; ++id)
				if (id != 10)
					_state.setB(World::kTroopTable + (id - 1) * World::kTroopSize + 26, 1);
			const uint record = World::kTroopTable + 9 * World::kTroopSize;
			_state.setB(record + 25, _state.b(record + 25) | 4);
			if (!_world.issueMoveOrder(10, 3)) error("cannot stage initial return order");
			if (Common::String(variant) == "return-initial-captured")
				_state.setB(record + 3, _state.b(record + 3) | 0x20);
			const uint dest = Location::kTableOffset + 3 * Location::kRecordSize;
			_state.setB(dest + 10, _state.b(dest + 10) | 2);
		}
		if (variant && Common::String(variant) == "surplus") {
			speedrunEquip(3, 1);
			const char *path = getenv("DUNE_ATOMICS_AFTER");
			FILE *file = path ? fopen(path, "wb") : nullptr;
			if (!file || fwrite(_state.vars, 1, sizeof(_state.vars), file) != sizeof(_state.vars))
				exit(43);
			fclose(file);
			exit(0);
		}
		speedrunFinalAttack();
		exit(42); // the expected first-iteration probe did not run
	}
