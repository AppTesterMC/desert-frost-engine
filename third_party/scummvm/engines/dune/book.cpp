/* ScummVM - Graphic Adventure Engine
 *
 * ScummVM is the legal property of its developers, whose names
 * are too numerous to list here. Please refer to the COPYRIGHT
 * file distributed with this source distribution.
 *
 * This file is part of the Dune engine.
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

#include "dune/amiga.h"
#include "dune/book.h"

#include "common/system.h"
#include "common/util.h"

#include "graphics/paletteman.h"
#include "graphics/surface.h"

#include "dune/debug.h"
#include "dune/dialogue.h"
#include "dune/panel.h"
#include "dune/resource.h"
#include "dune/sprite.h"
#include "dune/text.h"

namespace Dune {

enum {
	kEncyclopediaCharacter = 16,
	kEncyclopediaList = 7,
	kCoverFrames = 3,
	kTileFrame = 3,
	kFirstLetterFrame = 5,
	kInkColour = 94,
	// The Amiga's BOOK.HSQ: an ornament (0), the drop capitals (1-9), three
	// small pieces, the cover (13) and the page (14) as pictures; its ink is
	// the darkest brown of the sheet (30).
	kAmigaFirstLetterFrame = 1,
	kAmigaCoverFrame = 13,
	kAmigaPageFrame = 14,
	kAmigaInkColour = 30,
	kPageWidth = 320,
	kPageHeight = 152,
	kTileWidth = 33,
	kTileHeight = 29,
	kTextLeft = 12,
	kTextRight = 308,
	kTextTop = 6,
	kLineHeight = 10,
	kLinesPerPage = 14,
	kDropCapLines = 3,
	kDropCapWidth = 34,
	// The DOS CD's page (descriptor ds:2265, seg000:8d22-8d40 and b039-b103).
	kCdTextLeft = 60,
	kCdTextWidth = 210,
	kCdTextTop = 10,
	kCdTextHeight = 132,
	kCdInkColour = 100,
	kCdNumberColour = 83,
	kCdOrnamentFrame = 4,
	kCdStripFrame = 14, ///< BOOK.HSQ 14-25: a face for each video.
	kCdBookmark = 0x11bf, ///< The journal address of the page last seen, saved with the game.
	kCdJournalStart = 0xaa,
	kCdTitleCommand = 258 ///< COMMANDx of topic 0; Paul Atreides, Spice, The Fremen follow (b0be-b0c5).
};

static const char kDropCapLetters[] = "ADELOPSTU"; // BOOK.HSQ frames 5-13
// How far the CD moves the pen past each of those capitals (seg000:d0d9).
static const byte kCdDropCapWidths[] = { 33, 30, 28, 33, 25, 24, 24, 23, 31 };

// The journal words that have a video (table ds:2426, seg000:b254), and the
// video each plays: entries 25-36 of the executable's file table (b1ee-b23c).
static const struct {
	uint16 word;
	const char *video;
} kCdClips[] = {
	{ 0x8456, "IRULAN.HNM" }, { 0x8457, "SEQA.HNM" }, { 0x8459, "SEQL.HNM" }, { 0x0884, "SEQM.HNM" },
	{ 0x1939, "SEQP.HNM" }, { 0x845c, "SEQG.HNM" }, { 0x2199, "SEQJ.HNM" }, { 0x2a3a, "SEQK.HNM" },
	{ 0x845d, "SEQI.HNM" }, { 0x3a79, "SEQD.HNM" }, { 0x8461, "SEQN.HNM" }, { 0x08ae, "SEQR.HNM" }
};

Book::Book(OSystem *system, Resource &resources, StartupLog &log, Panel &panel, SentenceBank &sentences,
		Dialogue &dialogue, Conditions &conditions, GameState &state) :
		_system(system), _resources(resources), _log(log), _panel(panel), _sentences(sentences), _dialogue(dialogue),
		_conditions(conditions), _state(state), _sheet(nullptr), _cover(true), _topic(kTopicAll), _page(0) {
}

Book::~Book() {
	delete _sheet;
}

bool Book::open() {
	if (!_sheet) {
		Common::Array<byte> data;
		if (!_resources.load("BOOK.HSQ", data)) {
			_log.line("Book: BOOK.HSQ missing");
			return false;
		}
		_sheet = new Sprite(_system, data);
	}
	_cover = true;
	_topic = kTopicAll;
	_page = 0;
	_pages.clear();
	collect();
	return true;
}

uint Book::pageCount() const {
	return _resources.dosCd() ? _lines.size() : _pages.size();
}

uint Book::topicCount() const {
	return _resources.dosCd() ? (uint)kCdTopicCount : (uint)kTopicCount;
}

uint16 Book::rowCommand(uint row) const {
	if (!_resources.dosCd())
		return (uint16)(kCommandAllTopics + row);
	if (row == kTopicAll)
		return kCdCommandAllTopics;
	return (uint16)(row < kCdTopicCount ? kCdCommandFirstTopic + row - 1 : kCdCommandCloseBook);
}

void Book::setTopic(uint topic) {
	topic = topic < topicCount() ? topic : (uint)kTopicAll;
	// seg000:af86-af8a: the CD stays where it is for a topic with no line.
	if (_resources.dosCd() && !topicAvailable(topic))
		return;
	_topic = topic;
	_cover = false;
	_page = 0;
	paginate();
	rememberPage();
	_log.line(Common::String::format("Book: topic %u, %u page(s)", _topic, pageCount()));
}

void Book::rememberPage() {
	if (!_resources.dosCd() || _cover || _page >= _lines.size())
		return;
	_state.setW(kCdBookmark, (uint16)(kCdJournalStart + 2 * (_paragraphs[_lines[_page]].number - 1)));
	_log.line(Common::String::format("Book: page of line %u", _paragraphs[_lines[_page]].number));
}

bool Book::nextPage() {
	if (_cover && !_resources.dosCd()) {
		setTopic(_topic);
		return false;
	}
	if (_cover) {
		// seg000:afb5-afc4: the cover opens at the page last seen, with the
		// topic the book was left in.
		_cover = false;
		paginate();
		const uint mark = _state.w(kCdBookmark);
		for (_page = 0; _page < _lines.size() && kCdJournalStart + 2 * (_paragraphs[_lines[_page]].number - 1) < mark; ++_page) {
		}
		if (_page >= _lines.size())
			_page = 0;
	} else if (_page + 1 < pageCount()) {
		++_page;
	} else {
		return _resources.dosCd();
	}
	rememberPage();
	return false;
}

void Book::previousPage() {
	if (_cover)
		return;
	if (_page) {
		--_page;
		rememberPage();
	} else if (_resources.dosCd() || _resources.dosFloppy()) {
		// Floppy CS:afd4, CD seg000:b024: before the first page, the cover.
		_cover = true;
		_log.line("Book: back to the cover");
	}
}

void Book::showCover() {
	_cover = true;
}

const char *Book::clip() const {
	if (!_resources.dosCd() || _cover || _page >= _lines.size())
		return nullptr;
	const uint16 word = _state.notebook[_paragraphs[_lines[_page]].number - 1];
	for (uint i = 0; i < ARRAYSIZE(kCdClips); ++i)
		if (kCdClips[i].word == word)
			return kCdClips[i].video;
	return nullptr;
}

bool Book::topicAvailable(uint topic) const {
	if (topic == kTopicAll)
		return true;
	for (uint i = 0; i < _paragraphs.size(); ++i)
		if (_paragraphs[i].topic == topic)
			return true;
	return false;
}

void Book::collect() {
	// Game time is suspended while the book is open. The topic menu and
	// the pages share the same entries until the player next opens it.
	_paragraphs.clear();
	Dialogue::Entry entry;
	uint offset = _dialogue.listOffset(kEncyclopediaCharacter, kEncyclopediaList);
	// Floppy CS:B0DB and CD seg000:b147-b179 read the journal alone, in
	// recorded order: floppy B105 and CD b17a have already recorded the first
	// eligible encyclopedia entry at each trigger.
	while (!_resources.dosFloppy() && !_resources.dosCd() && _dialogue.entryAt(offset, entry)) {
		const uint topic = (entry.flags2 >> 2) & 0x0f;
		if (_conditions.evaluate(entry.condition, _state)) {
			Paragraph paragraph;
			paragraph.topic = topic;
			paragraph.text = _sentences.text((uint16)((entry.sentence + 1) | SentenceBank::kPhraseFlag),
					_dialogue.secondPhraseFile(offset), _state);
			_paragraphs.push_back(paragraph);
		}
		offset += 4;
	}
	for (uint i = 0; i < _state.notebook.size(); ++i) {
		const uint character = _state.notebook[i] >> 11;
		// Floppy CS:B0EF and CD seg000:b164 add the dialogue block base plus
		// two to the word's index.
		const uint entryOffset = (_state.notebook[i] & 0x7ff) * 4 + (_resources.dosFloppy() || _resources.dosCd() ? 2 : 0);
		if (!_dialogue.entryAt(entryOffset, entry))
			continue;
		const uint topic = (entry.flags2 >> 2) & 0x0f;
		Paragraph paragraph;
		paragraph.topic = topic;
		paragraph.flags2 = entry.flags2;
		paragraph.number = i + 1;
		if (_resources.dosCd()) {
			// seg000:b157-b171: only bits 2-4 choose the topic.
			paragraph.topic = (entry.flags2 & 0x1c) >> 2;
			// seg000:b05c-b05f, b135: a header that begins with a space is none.
			// Its carriage return stays (88f1, 8944; b13d overwrites only the
			// terminator), so the speaker stands on a line of his own.
			paragraph.header = _sentences.command(kCdJournalHeaderBase + character, true);
			if (paragraph.header.hasPrefix(" "))
				paragraph.header.clear();
		} else if (!_resources.dosFloppy() || character != kEncyclopediaCharacter) {
			paragraph.header = _sentences.command(kJournalHeaderBase + character);
		}
		paragraph.text = _sentences.text((uint16)((entry.sentence + 1) | SentenceBank::kPhraseFlag),
				_dialogue.secondPhraseFile(entryOffset), _state);
		_paragraphs.push_back(paragraph);
		if (_resources.dosCd()) {
			Common::String preview(paragraph.text.c_str(), MIN<uint>(paragraph.text.size(), 40));
			_log.line(Common::String::format("Book: journal %04x, entry %u: \"%s\"", _state.notebook[i], entryOffset,
					preview.c_str()));
		}
	}
	if (_resources.dosCd())
		_log.line(Common::String::format("Book: %u line(s)", _paragraphs.size()));
}

void Book::wrap(const Common::String &text, int narrowLines, Common::Array<Common::String> &lines) const {
	Common::String line, word;
	for (uint i = 0; i <= text.size(); ++i) {
		const char c = i < text.size() ? text[i] : ' ';
		if (c != ' ' && c != '\r' && (byte)c != SentenceBank::kPageBreak) {
			word += c;
			continue;
		}
		if (!word.empty()) {
			const int width = (int)lines.size() < narrowLines ? kTextRight - kTextLeft - kDropCapWidth
															   : kTextRight - kTextLeft;
			const Common::String candidate = line.empty() ? word : line + " " + word;
			if (!line.empty() && _panel.textWidth(candidate.c_str(), false) > width) {
				lines.push_back(line);
				line = word;
			} else {
				line = candidate;
			}
			word.clear();
		}
		if (c == '\r') {
			lines.push_back(line);
			line.clear();
		}
	}
	if (!line.empty())
		lines.push_back(line);
}

void Book::paginate() {
	_pages.clear();
	_lines.clear();
	if (_resources.dosCd()) {
		// seg000:b147-b179: a line with no topic bits is in every topic.
		for (uint i = 0; i < _paragraphs.size(); ++i)
			if (_topic == kTopicAll || !_paragraphs[i].topic || _paragraphs[i].topic == _topic)
				_lines.push_back(i);
		return;
	}

	Common::Array<Row> rows;
	for (uint i = 0; i < _paragraphs.size(); ++i) {
		const Paragraph &paragraph = _paragraphs[i];
		if (_topic != kTopicAll && _topic != paragraph.topic)
			continue;
		Common::String text = paragraph.text;
		int dropCap = -1;
		if (paragraph.header.empty() && !text.empty()) {
			const char *letter = strchr(kDropCapLetters, toupper(text[0]));
			if (letter && *letter) {
				dropCap = (amigaRelease() ? kAmigaFirstLetterFrame : kFirstLetterFrame) + (int)(letter - kDropCapLetters);
				text.deleteChar(0);
			}
		}
		// Paragraphs are separated by a blank row, and one with a drop
		// capital starts on a fresh page when fewer than three rows remain.
		if (!rows.empty()) {
			Row blank = { "", -1, false };
			rows.push_back(blank);
			const uint used = rows.size() % kLinesPerPage;
			if (dropCap >= 0 && used && used > kLinesPerPage - kDropCapLines)
				while (rows.size() % kLinesPerPage)
					rows.push_back(blank);
		}
		if (!paragraph.header.empty()) {
			Row header = { paragraph.header, -1, false };
			rows.push_back(header);
		}
		Common::Array<Common::String> lines;
		wrap(text, dropCap >= 0 ? kDropCapLines : 0, lines);
		for (uint j = 0; j < lines.size(); ++j) {
			Row row = { lines[j], j == 0 ? dropCap : -1, dropCap >= 0 && j < kDropCapLines };
			rows.push_back(row);
		}
		// A drop capital spans three rows: keep the space beside it.
		for (uint j = lines.size(); dropCap >= 0 && j < kDropCapLines; ++j) {
			Row row = { "", -1, true };
			rows.push_back(row);
		}
	}
	for (uint i = 0; i < rows.size(); i += kLinesPerPage) {
		Common::Array<Row> page;
		for (uint j = i; j < rows.size() && j < i + kLinesPerPage; ++j)
			page.push_back(rows[j]);
		_pages.push_back(page);
	}
	if (_pages.empty())
		_pages.push_back(Common::Array<Row>());
}

void Book::draw(Graphics::ManagedSurface &surface) {
	surface.fillRect(Common::Rect(0, 0, kPageWidth, kPageHeight), 0);
	if (!_sheet)
		return;
	_sheet->setPalette();
	const byte black[3] = { 0, 0, 0 };
	_system->getPaletteManager()->setPalette(black, 0, 1);
	if (amigaRelease())
		amigaMirrorUiColours(_system);

	// The page is composed in a view-sized surface so the tiles cannot
	// spill into the panel rows.
	Graphics::Surface view;
	view.create(kPageWidth, kPageHeight, Graphics::PixelFormat::createFormatCLUT8());
	const bool amiga = amigaRelease();
	const byte ink = amiga ? kAmigaInkColour : _resources.dosCd() ? kCdNumberColour : kInkColour; // the page's edge
	if (amiga) {
		_sheet->drawFrame(_cover ? kAmigaCoverFrame : kAmigaPageFrame, &view, 0, 0);
	} else if (_cover) {
		for (uint frame = 0; frame < kCoverFrames; ++frame)
			_sheet->drawFrame(frame, &view, 0, 0);
	} else {
		for (int y = 0; y < kPageHeight; y += kTileHeight)
			for (int x = 0; x < kPageWidth; x += kTileWidth)
				_sheet->drawFrame(kTileFrame, &view, x, y);
		view.hLine(0, 0, kPageWidth - 1, ink);
		view.hLine(0, kPageHeight - 1, kPageWidth - 1, ink);
		view.vLine(0, 0, kPageHeight - 1, ink);
		view.vLine(kPageWidth - 1, 0, kPageHeight - 1, ink);
	}
	surface.copyRectToSurface(view, 0, 0, Common::Rect(0, 0, kPageWidth, kPageHeight));
	view.free();

	if (!_cover && _resources.dosCd())
		drawCdPage(surface);
	if (_cover || _page >= _pages.size())
		return;
	const Common::Array<Row> &rows = _pages[_page];
	for (uint i = 0; i < rows.size(); ++i) {
		const int y = kTextTop + (int)i * kLineHeight;
		if (rows[i].dropCap >= 0)
			_sheet->drawFrame(rows[i].dropCap, surface.surfacePtr(), kTextLeft, y);
		if (!rows[i].text.empty())
			_panel.drawText(surface, rows[i].text.c_str(), kTextLeft + (rows[i].indented ? kDropCapWidth : 0), y,
					ink, false);
	}
}

void Book::drawCdPage(Graphics::ManagedSurface &surface) {
	if (_page >= _lines.size())
		return;
	const Paragraph &paragraph = _paragraphs[_lines[_page]];
	// The header and the sentence are one text (b059-b07d); the sentence's
	// further pages are not shown (b08e draws one).
	Common::String text = paragraph.header.empty() ? paragraph.text : paragraph.header + " " + paragraph.text;
	for (uint i = 0; i < text.size(); ++i)
		if ((byte)text[i] == SentenceBank::kPageBreak)
			text = Common::String(text.c_str(), i);

	// d0ff: the page's first letter is a capital from the sheet if it has one.
	const char *letter = text.empty() ? nullptr : strchr(kDropCapLetters, text[0]);
	const int cap = letter && *letter ? (int)(letter - kDropCapLetters) : -1;
	const int indent = cap < 0 ? 0 : kCdDropCapWidths[cap] - _panel.textWidth(Common::String(text[0]).c_str(), false);
	Common::Array<BookLine> lines;
	layoutBookText(_panel, text, kCdTextWidth, indent, lines);

	// 8b66-8b88: the lines are centred in the box.
	int y = kCdTextTop + MAX<int>(0, kCdTextHeight - (int)lines.size() * kLineHeight) / 2;
	for (uint i = 0; i < lines.size(); ++i, y += kLineHeight) {
		int x = kCdTextLeft, pad = lines[i].pad;
		for (uint j = 0; j < lines[i].words.size(); ++j) {
			Common::String word = lines[i].words[j];
			if (!i && !j && cap >= 0) {
				_sheet->drawFrame(kFirstLetterFrame + cap, surface.surfacePtr(), x, MAX(0, y - 19));
				x += kCdDropCapWidths[cap];
				word.deleteChar(0);
			}
			_panel.drawText(surface, word.c_str(), x, y, kCdInkColour, false);
			x += _panel.textWidth(word.c_str(), false) + lines[i].advance + (pad-- > 0 ? 1 : 0);
		}
	}
	// b094-b0b2: the ornament halfway between the text and row 140.
	if (y <= 140 && y + (140 - y) / 2 < 138)
		_sheet->drawFrame(kCdOrnamentFrame, surface.surfacePtr(), 147, y + (140 - y) / 2);
	// b0b5-b0d1: no topic under the journal's first line.
	if (paragraph.number > 1)
		_panel.drawText(surface, _sentences.command(kCdTitleCommand + ((paragraph.flags2 & 0x0c) >> 2)).c_str(), 250, 139,
				kCdInkColour, false);
	// b0d4-b100: two small digits, the first blank below ten.
	Common::String number = Common::String::format("%2u", paragraph.number % 100);
	_panel.drawText(surface, number.c_str(), 306, 3, kCdNumberColour, true);
	// b103-b122: three frames of film with a face, if the line has a video.
	if (const char *video = clip())
		for (uint i = 0; i < ARRAYSIZE(kCdClips); ++i)
			if (kCdClips[i].video == video)
				for (uint frame = 0; frame < 3; ++frame)
					_sheet->drawFrame(kCdStripFrame + i, surface.surfacePtr(), 6, 5 + 12 * frame);
}

} // namespace Dune
