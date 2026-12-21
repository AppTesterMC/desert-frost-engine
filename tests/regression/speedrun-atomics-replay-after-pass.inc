		// Private fault: every palace-adjacent destination is under attack.
		if (const char *variant = getenv("DUNE_ATOMICS_CASE")) {
			if (Common::String(variant) == "return-initial-captured" && p == 1) {
				const uint record = World::kTroopTable + 9 * World::kTroopSize;
				_state.setB(record + 3, _state.b(record + 3) & ~0x20);
			}
			if (Common::String(variant) == "stalled" && p == 0) {
				const uint record = World::kTroopTable + 9 * World::kTroopSize;
				_state.setW(record + 6, lastLongitude[10]);
				_state.setW(record + 8, lastLatitude[10]);
			}
			const bool soleFetcher = Common::String(variant).hasPrefix("sole-fetch-");
			const bool soleRecovery = Common::String(variant) == "sole-fetch-recover";
			const bool fetchPaused = Common::String(variant).hasPrefix("fetch-paused");
			const bool fetchPausedRecover = Common::String(variant) == "fetch-paused-recover";
			if (soleFetcher || fetchPaused) {
				const uint record = World::kTroopTable + 9 * World::kTroopSize;
				static uint16 heldLongitude = 0, heldLatitude = 0;
				if (p == 0) {
					if (fetch[10] != 3 || !(_state.b(record + 3) & 0x40))
						error("sole fetch fixture expected troop 10 moving to place 3");
					// Synthetic isolation: all other troops are ineligible for
					// pickup or replanning, without modifying their equipment.
					for (uint id = 1; id <= World::kTroops; ++id) {
						if (id == 10) continue;
						const uint other = World::kTroopTable + (id - 1) * World::kTroopSize;
						_state.setB(other + 3, _state.b(other + 3) | 0x80);
						fetch[id] = -1;
					}
					if (fetchPaused)
						_state.setW(record + 0x12, _state.w(record + 0x12) | 0x400);
				} else if (p == 1) {
					if (!(_state.b(record + 3) & 0x40)) error("sole fetcher already arrived");
					heldLongitude = _state.w(record + 6);
					heldLatitude = _state.w(record + 8);
				} else if (soleFetcher && (p <= 20 || !soleRecovery)) {
					_state.setW(record + 6, heldLongitude);
					_state.setW(record + 8, heldLatitude);
				} else if (fetchPausedRecover && p == 21) {
					_state.setW(record + 0x12, _state.w(record + 0x12) & ~0x400);
				}
			}
			const bool onlySafe = Common::String(variant) == "return-only-safe";
			const bool returnStall = Common::String(variant) == "return-moving-stall" || onlySafe;
			const bool returnHostile = Common::String(variant) == "return-moving-hostile" ||
					Common::String(variant) == "return-moving-paused-hostile";
			const bool returnPaused = Common::String(variant).hasPrefix("return-moving-paused");
			const bool returnPausedRecover = Common::String(variant) == "return-moving-paused-recover";
			if ((returnStall || returnHostile || returnPaused) && p == 0) {
				// Synthetic carrier outside the palace. Reduce other populations
				// so unrelated arrivals cannot end the bounded diagnostic early.
				for (uint id = 1; id <= World::kTroops; ++id)
					if (id != 10)
						_state.setB(World::kTroopTable + (id - 1) * World::kTroopSize + 26, 1);
				const uint record = World::kTroopTable + 9 * World::kTroopSize;
				for (uint place = 0; place < _world.locationCount(); ++place) {
					uint link = Location::kTableOffset + place * Location::kRecordSize + 9;
					for (uint n = 0; n < World::kTroops && _state.b(link); ++n) {
						const uint id = _state.b(link);
						if (id > World::kTroops) error("invalid troop chain in staged return");
						if (id == 10) { _state.setB(link, _state.b(record + 1)); break; }
						link = World::kTroopTable + (id - 1) * World::kTroopSize + 1;
					}
				}
				const uint here = Location::kTableOffset + 5 * Location::kRecordSize;
				_state.setB(record + 1, _state.b(here + 9));
				_state.setB(here + 9, 10);
				_state.setW(record + 4, here);
				_state.setB(record + 3, 4);
				_state.setB(record + 25, _state.b(record + 25) | 4);
				fetch[10] = -1;
			} else if ((returnStall || returnHostile || returnPaused) && p >= 1) {
				const uint record = World::kTroopTable + 9 * World::kTroopSize;
				static uint16 heldLongitude = 0, heldLatitude = 0;
				if (p == 1) {
					if (!(_state.b(record + 3) & 0x40) || _world.troopPlace(10) != 3)
						error("staged carrier did not remain moving toward place 3");
					heldLongitude = _state.w(record + 6);
					heldLatitude = _state.w(record + 8);
					if (returnHostile) {
						const uint dest = Location::kTableOffset + 3 * Location::kRecordSize;
						_state.setB(dest + 10, _state.b(dest + 10) | 2);
					}
					if (returnPaused)
						_state.setW(record + 0x12, _state.w(record + 0x12) | 0x400);
				} else if (returnStall) {
					_state.setW(record + 6, heldLongitude);
					_state.setW(record + 8, heldLatitude);
				} else if (returnPausedRecover && p == 21) {
					_state.setW(record + 0x12, _state.w(record + 0x12) & ~0x400);
				}
				if (onlySafe) {
					for (uint place : {2u, 4u}) {
						const uint dest = Location::kTableOffset + place * Location::kRecordSize;
						_state.setB(dest + 10, _state.b(dest + 10) | 2);
					}
				}
			}
			const bool prospector = Common::String(variant).hasPrefix("prospector-");
			if (prospector && p == 0) {
				// Synthetic control: relocate troop 3, preserve a well-formed
				// location chain, and stage an explicit prospecting queue.
				const uint record = World::kTroopTable + 2 * World::kTroopSize;
				const int from = _world.troopPlace(3);
				if (from < 0) error("prospector fixture requires a known place");
				uint link = Location::kTableOffset + from * Location::kRecordSize + 9;
				while (_state.b(link) && _state.b(link) != 3)
					link = World::kTroopTable + (_state.b(link) - 1) * World::kTroopSize + 1;
				if (_state.b(link) != 3) error("prospector missing from place list");
				_state.setB(link, _state.b(record + 1));
				const uint here = Location::kTableOffset + 5 * Location::kRecordSize;
				_state.setB(record + 1, _state.b(here + 9));
				_state.setB(here + 9, 3);
				_state.setW(record + 4, here);
				_state.setB(record + 3, 4);
				_state.setB(record + 25, _state.b(record + 25) | 4);
				const uint target = Common::String(variant) == "prospector-safe" ? 4 : 10;
				_world.setProspectorDestination(0, Common::String(variant) == "prospector-empty" ? 0 : _world.placeOffset(target));
				_world.setProspectorDestination(1, 0);
				_world.setProspectorDestination(2, 0);
			}
			const bool refusal = Common::String(variant) == "return-refusal";
			const bool recover = Common::String(variant) == "return-recover";
			const bool alternate = Common::String(variant) == "return-alternate";
			const bool captureRecover = Common::String(variant) == "return-capture-recover";
			if ((refusal || recover || alternate || captureRecover) && p == 0) {
				const uint here = Location::kTableOffset + 5 * Location::kRecordSize;
				const uint record = World::kTroopTable + (10 - 1) * World::kTroopSize;
				fetch[10] = 5;
				_state.setB(record + 3, 6);
				_state.setW(record + 4, here);
				_state.setB(record + 1, _state.b(here + 9));
				_state.setB(here + 9, 10);
				_state.setB(here + 25, _state.b(here + 25) + 1);
				for (uint place = 2; place <= 4; ++place) {
					if (alternate && place != 3)
						continue;
					const uint location = Location::kTableOffset + place * Location::kRecordSize;
					_state.setB(location + 10, _state.b(location + 10) | 2);
				}
			} else if ((recover && p == 1) || (captureRecover && p == 2)) {
				if (captureRecover) {
					const uint record = World::kTroopTable + (10 - 1) * World::kTroopSize;
					_state.setB(record + 3, _state.b(record + 3) & ~0x20);
				}
				for (uint place = 2; place <= 4; ++place) {
					const uint location = Location::kTableOffset + place * Location::kRecordSize;
					_state.setB(location + 10, _state.b(location + 10) & ~2);
				}
			} else if (captureRecover && p == 1) {
				const uint record = World::kTroopTable + (10 - 1) * World::kTroopSize;
				_state.setB(record + 3, _state.b(record + 3) | 0x20);
			}
		}
