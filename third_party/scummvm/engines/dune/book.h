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

#ifndef ENGINES_DUNE_BOOK_H
#define ENGINES_DUNE_BOOK_H

#include "common/array.h"
#include "common/scummsys.h"
#include "common/str.h"

#include "graphics/managed_surface.h"

class OSystem;

namespace Dune {

class Conditions;
class Dialogue;
struct GameState;
class Panel;
class Resource;
class SentenceBank;
class Sprite;
class StartupLog;

/** A line of text as the DOS balloons and the CD book set it: the words and the pixels between them. */
struct BookLine {
	Common::Array<Common::String> words;
	int advance, pad; ///< Each gap is advance wide, the first pad of them one pixel more.
};

/**
 * The DOS line layout (CD seg000:8e16, floppy CS:99d3) in the 9-row font,
 * @p width pixels wide, the first line @p indent pixels shorter. Defined in
 * scene.cpp beside the balloons, which use the same routine.
 */
void layoutBookText(const Panel &panel, const Common::String &text, int width, int indent, Common::Array<BookLine> &lines);

/**
 * The book behind the panel's book icon: Paul's journal.
 *
 * BOOK.HSQ holds the cover (frames 0-2), the parchment tile (3, 33x29),
 * the drop capitals A D E L O P S T U (5-13) and two ornaments. The text
 * comes from two places, both filtered by the topic chosen in the command
 * box (COMMAND 214-218: all, politics, Paul on Dune, spice, the Fremen):
 *
 *  - the encyclopedia paragraphs, DIALOGUE.HSQ character 16 list 7, one per
 *    entry whose condition holds (most open with a story phase), the topic
 *    in bits 2-5 of the entry's third byte;
 *  - the journal: lines characters said that carry the same topic bits,
 *    recorded by the conversation code (GameState::notebook) and shown
 *    under the speaker's header (COMMAND 230 + character).
 *
 * The DOS CD (seg000:b039) shows the journal alone, one recorded line to a
 * page, laid out as a balloon between x 60 and 270 and centred in the height,
 * with the entry's number top right and its topic bottom right.
 *
 * The other releases' layout (page tile, ink colour 94, drop capitals)
 * follows swift-dune's Book.swift: paragraphs in the 9-row font, 14 lines a
 * page, a tap on the right half of the page turning forward and on the left
 * half back.
 */
class Book {
public:
	enum {
		kTopicAll = 0,
		kTopicCount = 5,
		kCommandAllTopics = 214, ///< COMMANDx sentence of the first command row
		kJournalHeaderBase = 230, ///< COMMANDx sentence of "And the Duke said to Paul:"
		// The DOS CD's own numbers (its menu ds:2034, seg000:b05c): no
		// Politics; ALL, PAUL ON DUNE, SPICE, THE FREMEN and Close book.
		kCdTopicCount = 4,
		kCdCommandAllTopics = 226,
		kCdCommandCloseBook = 227,
		kCdCommandFirstTopic = 228,
		kCdJournalHeaderBase = 242
	};

	Book(OSystem *system, Resource &resources, StartupLog &log, Panel &panel, SentenceBank &sentences,
		 Dialogue &dialogue, Conditions &conditions, GameState &state);
	~Book();

	/** Load the sheet and show the cover. */
	bool open();
	bool onCover() const { return _cover; }
	uint topic() const { return _topic; }
	uint page() const { return _page; }
	uint pageCount() const;
	bool topicAvailable(uint topic) const;
	/** The topics the release's book has; the row numbered so is the CD's "Close book". */
	uint topicCount() const;
	/** COMMANDx sentence of command row @p row. */
	uint16 rowCommand(uint row) const;

	void setTopic(uint topic);
	/**
	 * From the cover: the first page (DOS CD: the page last seen); otherwise
	 * the next page when there is one. True when the DOS CD's book is turned
	 * past its last page, where it plays CREDITS.HNM (seg000:b006-b01e).
	 */
	bool nextPage();
	/** From the first page back to the cover (floppy CS:afd4, CD seg000:b024). */
	void previousPage();
	void showCover();
	/** DOS CD: the video behind the film strip on this page, or nullptr (table ds:2426). */
	const char *clip() const;

	/** Draw the cover or the current page into rows 0-151 of @p surface. */
	void draw(Graphics::ManagedSurface &surface);

private:
	struct Paragraph {
		uint topic;
		Common::String header; ///< The speaker, for journal lines.
		Common::String text;
		byte flags2;   ///< DOS CD: the entry's topic bits.
		uint number;   ///< DOS CD: the page number, the line's place in the journal.
	};
	struct Row {
		Common::String text;
		int dropCap;   ///< BOOK.HSQ frame drawn in front of this row, or -1.
		bool indented; ///< Set beside a drop capital.
	};

	void collect();
	void wrap(const Common::String &text, int narrowLines, Common::Array<Common::String> &lines) const;
	void paginate();
	void drawCdPage(Graphics::ManagedSurface &surface);
	void rememberPage();

	OSystem *_system;
	Resource &_resources;
	StartupLog &_log;
	Panel &_panel;
	SentenceBank &_sentences;
	Dialogue &_dialogue;
	Conditions &_conditions;
	GameState &_state;

	Sprite *_sheet;
	bool _cover;
	uint _topic;
	uint _page;
	Common::Array<Paragraph> _paragraphs;
	Common::Array<Common::Array<Row> > _pages;
	Common::Array<uint> _lines; ///< DOS CD: the paragraphs of the topic, one page each.
};

} // namespace Dune

#endif // ENGINES_DUNE_BOOK_H
