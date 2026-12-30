/* Test-only macOS preload for real-time panel-fold replays. */
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <mach/thread_policy.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static void fail(const char *reason) {
	fprintf(stderr, "DUNE_PRECISE_TIMERS_FAIL %s\n", reason);
	exit(125);
}

__attribute__((constructor)) static void precise_timers(void) {
	mach_timebase_info_data_t timebase;
	if (!pthread_main_np())
		fail("the preload did not run on the main thread");
	if (mach_timebase_info(&timebase) != KERN_SUCCESS || !timebase.numer || !timebase.denom)
		fail("cannot read the Mach clock timebase");
	const double ticks_per_ms = 1e6 * timebase.denom / timebase.numer;
	thread_time_constraint_policy_data_t policy = {
		(uint32_t)(10 * ticks_per_ms), (uint32_t)(1 * ticks_per_ms),
		(uint32_t)(5 * ticks_per_ms), 1
	};
	mach_port_t self = mach_thread_self();
	kern_return_t result = thread_policy_set(self, THREAD_TIME_CONSTRAINT_POLICY,
			(thread_policy_t)&policy, THREAD_TIME_CONSTRAINT_POLICY_COUNT);
	mach_port_deallocate(mach_task_self(), self);
	if (result != KERN_SUCCESS)
		fail("macOS refused the thread timing policy");

	uint64_t maximum_us = 0;
	for (int i = 0; i < 5; ++i) {
		const struct timespec delay = { 0, 5000000 };
		const uint64_t start = mach_absolute_time();
		if (nanosleep(&delay, NULL) != 0)
			fail("a timing sample was interrupted");
		const uint64_t elapsed_us = (mach_absolute_time() - start) * timebase.numer / timebase.denom / 1000;
		if (elapsed_us > maximum_us)
			maximum_us = elapsed_us;
	}
	if (maximum_us > 20000)
		fail("a 5 ms timing sample exceeded 20 ms");
	fprintf(stderr, "DUNE_PRECISE_TIMERS_OK main-thread max-us=%llu\n", (unsigned long long)maximum_us);
}
