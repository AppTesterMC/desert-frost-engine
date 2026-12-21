		// Private probe: capture after the actual first pickup iteration.
		const char *probeCase = getenv("DUNE_ATOMICS_CASE");
		const bool delayed = probeCase && (Common::String(probeCase) == "return-recover" ||
				Common::String(probeCase) == "return-capture-recover");
		const bool returnStall = probeCase && (Common::String(probeCase) == "return-moving-stall" ||
				Common::String(probeCase) == "return-only-safe");
		const bool returnHostile = probeCase && (Common::String(probeCase) == "return-moving-hostile" ||
				Common::String(probeCase) == "return-moving-paused-hostile");
		const bool returnInitial = probeCase && Common::String(probeCase) == "return-initial-moving";
		const bool returnCaptured = probeCase && Common::String(probeCase) == "return-initial-captured";
		const bool soleFetcher = probeCase && (Common::String(probeCase) == "sole-fetch-stall" ||
				Common::String(probeCase) == "fetch-paused");
		const bool fetchRecover = probeCase && (Common::String(probeCase) == "sole-fetch-recover" ||
				Common::String(probeCase) == "fetch-paused-recover");
		const bool returnPaused = probeCase && Common::String(probeCase) == "return-moving-paused";
		const bool returnPausedRecover = probeCase && Common::String(probeCase) == "return-moving-paused-recover";
		const bool probeDone = returnStall || returnPaused || soleFetcher ? p == 20 : fetchRecover ? p == 60 :
				returnPausedRecover ? p == 35 : returnCaptured ? p == 7 : returnHostile || returnInitial ? p == 5 :
				delayed ? p == 4 : p == 0;
		if (probeDone && getenv("DUNE_ATOMICS_REPLAY")) {
			const char *path = getenv("DUNE_ATOMICS_AFTER");
			FILE *file = path ? fopen(path, "wb") : nullptr;
			if (!file || fwrite(_state.vars, 1, sizeof(_state.vars), file) != sizeof(_state.vars))
				exit(43);
			fclose(file);
			exit(0);
		}
