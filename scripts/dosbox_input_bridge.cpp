// macOS input/read-only RAM bridge for the installed DOSBox-X SDL2 build.
// Runs requests on the emulator's event thread. The DOS game is unchanged.
#include <SDL.h>
#include <dlfcn.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <fcntl.h>
#include <unistd.h>
#include <cerrno>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sstream>
#include <string>

namespace {
int listener = -1, client = -1;
bool initialized = false, quitting = false;
char boundPath[108] = {};
std::string incoming, outgoing;
using Move = void (*)(float, float, float, float, bool);
using Button = void (*)(unsigned char);
using Key = void (*)(int, bool);
Move moveMouse = nullptr;
Button pressMouse = nullptr, releaseMouse = nullptr;
Key pressKey = nullptr;
uint8_t **memory = nullptr;
uintptr_t *segments = nullptr;
int *hostX = nullptr, *hostY = nullptr, *hostWidth = nullptr, *hostHeight = nullptr;
void (*updateDimensions)() = nullptr;

void initialize() {
	initialized = true;
	const char *path = std::getenv("DUNE_DOSBOX_CONTROL");
	if (!path || !*path)
		return;
	sockaddr_un addr{};
	if (std::strlen(path) >= sizeof(addr.sun_path)) {
		std::fprintf(stderr, "Dune input bridge: socket path too long\n");
		return;
	}
	moveMouse = reinterpret_cast<Move>(dlsym(RTLD_DEFAULT, "_Z17Mouse_CursorMovedffffb"));
	pressMouse = reinterpret_cast<Button>(dlsym(RTLD_DEFAULT, "_Z19Mouse_ButtonPressedh"));
	releaseMouse = reinterpret_cast<Button>(dlsym(RTLD_DEFAULT, "_Z20Mouse_ButtonReleasedh"));
	pressKey = reinterpret_cast<Key>(dlsym(RTLD_DEFAULT, "_Z15KEYBOARD_AddKey8KBD_KEYSb"));
	memory = reinterpret_cast<uint8_t **>(dlsym(RTLD_DEFAULT, "MemBase"));
	segments = reinterpret_cast<uintptr_t *>(dlsym(RTLD_DEFAULT, "Segs"));
	hostX = reinterpret_cast<int *>(dlsym(RTLD_DEFAULT, "user_cursor_x"));
	hostY = reinterpret_cast<int *>(dlsym(RTLD_DEFAULT, "user_cursor_y"));
	hostWidth = reinterpret_cast<int *>(dlsym(RTLD_DEFAULT, "user_cursor_sw"));
	hostHeight = reinterpret_cast<int *>(dlsym(RTLD_DEFAULT, "user_cursor_sh"));
	updateDimensions = reinterpret_cast<void (*)()>(dlsym(RTLD_DEFAULT, "_Z32UpdateUserCursorScreenDimensionsv"));
	if (!moveMouse || !pressMouse || !releaseMouse || !pressKey || !memory || !segments ||
			!hostX || !hostY || !hostWidth || !hostHeight || !updateDimensions) {
		std::fprintf(stderr, "Dune input bridge: DOSBox-X input/RAM symbols unavailable\n");
		return;
	}
	listener = socket(AF_UNIX, SOCK_STREAM, 0);
	if (listener < 0)
		return;
	addr.sun_family = AF_UNIX;
	std::strcpy(addr.sun_path, path);
	// The caller creates a unique socket path in its private run directory.
	if (bind(listener, reinterpret_cast<sockaddr *>(&addr), sizeof(addr)) || listen(listener, 1)) {
		std::fprintf(stderr, "Dune input bridge: bind failed: %s\n", std::strerror(errno));
		close(listener);
		listener = -1;
		return;
	}
	fcntl(listener, F_SETFL, O_NONBLOCK);
	std::strcpy(boundPath, path);
	std::fprintf(stderr, "Dune input bridge ready: %s\n", path);
}

std::string execute(const std::string &line) {
	std::istringstream input(line);
	std::string operation;
	input >> operation;
	if (operation == "PING")
		return "OK DOSBox-X native input bridge\n";
	if (operation == "DS")
		return "OK " + std::to_string(segments[3] & 0xffff) + "\n";
	if (operation == "MOVE") {
		int x = -1, y = -1;
		if (!(input >> x >> y) || x < 0 || x > 319 || y < 0 || y > 199)
			return "ERR MOVE needs game coordinates 0..319, 0..199\n";
		// SDL normally updates these emulator cursor coordinates before
		// Mouse_CursorMoved. Without them its integration fallback replaces
		// absolute motion with the last host position (zero in dummy video).
		updateDimensions();
		if (*hostWidth < 2 || *hostHeight < 2)
			return "ERR emulator display dimensions unavailable\n";
		*hostX = static_cast<int>(std::lround(x * (*hostWidth - 1) / 319.0));
		*hostY = static_cast<int>(std::lround(y * (*hostHeight - 1) / 199.0));
		moveMouse(0, 0, x / 319.0f, y / 199.0f, false);
		return "OK\n";
	}
	if (operation == "BUTTON") {
		int button = -1, down = -1;
		if (!(input >> button >> down) || button < 0 || button > 2 || (down != 0 && down != 1))
			return "ERR BUTTON needs index 0..2 and state 0/1\n";
		(down ? pressMouse : releaseMouse)(static_cast<unsigned char>(button));
		return "OK\n";
	}
	if (operation == "KEY") {
		int key = -1, down = -1;
		if (!(input >> key >> down) || key < 1 || key > 86 || (down != 0 && down != 1))
			return "ERR KEY needs a DOSBox key index and state 0/1\n";
		pressKey(key, down != 0);
		return "OK\n";
	}
	if (operation == "READ") {
		unsigned long address = 0, count = 0;
		if (!(input >> std::hex >> address >> count) || count > 65536 || address > 0x100000 ||
				count > 0x100000 - address || !*memory)
			return "ERR READ outside conventional memory\n";
		static const char hex[] = "0123456789abcdef";
		std::string reply = "OK ";
		reply.reserve(count * 2 + 4);
		for (unsigned long i = 0; i < count; ++i) {
			const uint8_t b = (*memory)[address + i];
			reply += hex[b >> 4];
			reply += hex[b & 15];
		}
		return reply + "\n";
	}
	if (operation == "QUIT") {
		quitting = true;
		return "OK\n";
	}
	return "ERR unknown request\n";
}

void service() {
	if (!initialized)
		initialize();
	if (listener < 0)
		return;
	if (client < 0) {
		client = accept(listener, nullptr, nullptr);
		if (client < 0)
			return;
		fcntl(client, F_SETFL, O_NONBLOCK);
		int yes = 1;
		setsockopt(client, SOL_SOCKET, SO_NOSIGPIPE, &yes, sizeof(yes));
		incoming.clear();
		outgoing.clear();
	}
	char bytes[512];
	ssize_t received;
	while ((received = recv(client, bytes, sizeof(bytes), 0)) > 0)
		incoming.append(bytes, static_cast<size_t>(received));
	if (received == 0 || (received < 0 && errno != EAGAIN && errno != EWOULDBLOCK) || incoming.size() > 4096) {
		close(client);
		client = -1;
		return;
	}
	size_t end;
	while ((end = incoming.find('\n')) != std::string::npos) {
		outgoing += execute(incoming.substr(0, end));
		incoming.erase(0, end + 1);
	}
	if (!outgoing.empty()) {
		const ssize_t sent = send(client, outgoing.data(), outgoing.size(), 0);
		if (sent > 0)
			outgoing.erase(0, static_cast<size_t>(sent));
	}
}
} // namespace

__attribute__((destructor)) static void closeBridge() {
	if (client >= 0) close(client);
	if (listener >= 0) close(listener);
	if (*boundPath) unlink(boundPath);
}

extern "C" int dunePollEvent(SDL_Event *event) {
	service();
	if (quitting && outgoing.empty() && event) {
		quitting = false;
		std::memset(event, 0, sizeof(*event));
		event->type = SDL_QUIT;
		return 1;
	}
	using Poll = int (*)(SDL_Event *);
	static Poll original = reinterpret_cast<Poll>(dlsym(RTLD_NEXT, "SDL_PollEvent"));
	return original ? original(event) : 0;
}

__attribute__((used)) static const struct {
	const void *replacement;
	const void *original;
} interposer __attribute__((section("__DATA,__interpose"))) = {
	reinterpret_cast<const void *>(dunePollEvent), reinterpret_cast<const void *>(SDL_PollEvent)
};
