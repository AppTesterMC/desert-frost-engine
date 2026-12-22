// Test-only adapter; the compiled engine object supplies the complete line selection,
// expansion, and dialogue finalization code. The scene's event callback is recorded.
#define FORBIDDEN_SYMBOL_ALLOW_ALL
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "common/array.h"
#include "common/str.h"
#include "dune/debug.h"
#include "dune/resource.h"
#define private public
#include "dune/dialogue.h"
#include "dune/text.h"
#undef private
namespace Dune {
StartupLog::StartupLog() : _file(nullptr) {}
StartupLog::~StartupLog() {}
void StartupLog::line(const Common::String &) {}
}
void error(const char *, ...) { std::abort(); }
static bool load(const char *path, Common::Array<byte> &data) {
    FILE *f = std::fopen(path, "rb");
    if (!f) return false;
    for (int c; (c=std::fgetc(f))!=EOF;) data.push_back(byte(c));
    std::fclose(f); return true;
}
static void onEvent(void *ctx, byte event, bool, uint) { *static_cast<unsigned *>(ctx) = event; }
int main(int argc, char **argv) {
    if (argc != 9) return 2;
    Dune::StartupLog log; Dune::Resource resource(false);
    Dune::Conditions conditions; Dune::Dialogue dialogue;
    Dune::SentenceBank bank(resource,log);
    Common::Array<byte> raw, original;
    if (!load(argv[1],conditions._data) || !load(argv[2],raw) || !load(argv[3],bank._commands) ||
        !load(argv[4],bank._phrases[0]) || !load(argv[5],bank._phrases[1]) || !load(argv[6], original)) return 3;
    dialogue._split=raw[0x70] | (uint(raw[0x71])<<8);
    byte header[8];
    while (std::fread(header,1,8,stdin)==8) {
        uint off=header[0] | (uint(header[1])<<8), who=header[2], list=header[3];
        byte said=header[4], mask=header[5];
        uint trial=header[6] | (uint(header[7])<<8);
        Dune::GameState state;
        std::memcpy(state.vars,original.data(),sizeof(state.vars));
        state.nameTable=0x11f8;
        if(std::fread(state.vars,1,257,stdin)!=257)return 4;
        dialogue._data=raw;
        // Header pointers are native-relocated; only copy actual record bytes.
        for (unsigned i=272; i<raw.size(); ++i) dialogue._data[i]=original[0xcfe9+i];
        dialogue._data[off]=(dialogue._data[off]&0x7f)|(said?0x80:0);
        const byte oldFlags=dialogue._data[off];
        unsigned event=0;
        Dune::Conversation conv(bank,dialogue,conditions,state,log);
        conv._character=who;conv._list=list;conv._searchOffset=off;
        conv._oneList=true;conv._mask=mask;conv.setEventHandler(onEvent,&event);
        bool has=conv.findEntry();
        uint selected=has?conv._current.offset:0xffff;
        std::printf("%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t",trial,off,said,selected,
                    has?conv._current.sentence+1:0,has?conv._current.action():0,oldFlags,has?conv._pages.size():0);
        if(has) {
            for(uint j=0;j<conv._pages.size();++j){
                if(j)std::printf("fe");
                const Common::String &page=conv._pages[j];
                for(uint k=0;k<page.size();++k)std::printf("%02x",byte(page[k]));
            }
            FILE *pre=std::fopen(argv[8], "wb");
            if (!pre || std::fwrite(state.vars,1,sizeof(state.vars),pre)!=sizeof(state.vars) || std::fclose(pre)) return 6;
            conv.finishEntry();
        }
        FILE *save=std::fopen(argv[7], "wb");
        if (!save || std::fwrite(state.vars,1,sizeof(state.vars),save)!=sizeof(state.vars) || std::fclose(save)) return 5;
        std::printf("\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\n",dialogue._data[off],
            has?dialogue._data[selected]:0,event, state.notebook.size(),state.notebook.empty()?0:state.notebook[0],state.b(0x19),state.b(0xc2),conv._gate,conv._paused,conv._bargainParty,conv._endAfter,state.b(0x9f));
    }
    return std::ferror(stdin)||std::ferror(stdout);
}
