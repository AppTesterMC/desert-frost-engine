	if (const char *outputPath = getenv("DUNE_SHIPMENT_PROBE_OUT")) {
		FILE *file = fopen(outputPath, "w");
		if (!file) exit(20);
		if (const char *snapshot = getenv("DUNE_SHIPMENT_PROBE_DS")) {
			FILE *input = fopen(snapshot, "rb");
			if (!input || fread(_state.vars, 1, sizeof(_state.vars), input) != sizeof(_state.vars)) exit(21);
			fclose(input);
		}
		const bool floppy = _resources.dosFloppy();
		byte seed[sizeof(_state.vars)];
		memcpy(seed,_state.vars,sizeof(seed));
		for (uint arm : {0u, 1u, 6u, 9u, 65535u}) {
			for (uint agreed : {0u, 54u}) {
				for (uint present : {0u, 8u}) {
					memcpy(_state.vars,seed,sizeof(seed));
					_state.setB(0x0b,8);
					_state.setW(0x12,present);
					_state.setW(0xc0,agreed);
					_state.setW(floppy ? 0x1156 : 0x1158,arm);
					fprintf(file,"gate %u %u %u %d\n",arm,agreed,present,_world.shipmentReady());
				}
			}
		}
		memcpy(_state.vars,seed,sizeof(seed));
		_state.setW(2,96); _state.setB(0x2a,0x5c);
		_state.setB(0xf8,0);
		uint16 cutscene,vision;
		_world.phaseCallback(0x5c,cutscene,vision);
		const uint16 stamped=_state.w(0x1156);
		_state.setB(0xb,8); _state.setW(0x12,8);
		_state.setB(0x9f,1); _state.setB(0x1a,1);
		_state.setW(0xb4,54); _state.setW(0xa0,125);
		_state.setW(0xbc,435);
		_world.duncanAccept(false);
		fprintf(file,"accepted %u %u %u %u %d\n",stamped,_state.w(0x1156),_state.w(0x1158),_state.w(0xc0),_world.shipmentReady());
		_world.shipSpice(_state.w(0xc0));
		fprintf(file,"shipped %u %u %u %u\n",_state.w(0x1156),_state.w(0x1158),_state.w(0xa0),_state.w(0xc0));
		if (floppy) {
			for (uint day : {8u,9u}) {
				_state.setW(2,day*16);
				_world.illnessNewDay();
				fprintf(file,"sickness %u %u %u %u\n",day,_state.w(0x1156),_state.b(0xf8),_state.w(0x11e8));
			}
		}
		fclose(file); exit(0);
	}
