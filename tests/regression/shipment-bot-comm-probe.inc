	// Private test-only continuation from a supplied original checkpoint.
	if (const char *outputPath = getenv("DUNE_SHIPMENT_PROBE_OUT")) {
		const char *snapshot = getenv("DUNE_SHIPMENT_PROBE_DS");
		FILE *input = snapshot ? fopen(snapshot, "rb") : nullptr;
		FILE *file = fopen(outputPath, "w");
		if (!input || !file || fread(_state.vars, 1, sizeof(_state.vars), input) != sizeof(_state.vars))
			exit(21);
		fclose(input);
		showRoom(_world.room());
		fprintf(file, "start room=%u stock=%u agreed=%u party=%u\n", _world.room(), _state.w(World::kSpiceStock), _state.w(World::kAgreed), _state.w(GameState::kPersonsWith));
		speedrunEnterRoom(12, true);
		speedrunConverse();
		fprintf(file, "walkway room=%u stock=%u agreed=%u party=%u\n", _world.room(), _state.w(World::kSpiceStock), _state.w(World::kAgreed), _state.w(GameState::kPersonsWith));
		speedrunEnterRoom(8, true);
		speedrunConverse();
		fprintf(file, "return room=%u stock=%u agreed=%u party=%u\n", _world.room(), _state.w(World::kSpiceStock), _state.w(World::kAgreed), _state.w(GameState::kPersonsWith));
		fclose(file);
		exit(0);
	}
