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

#ifndef DUNE_OPTIONS_H
#define DUNE_OPTIONS_H

#include "gui/options.h"
#include "gui/widget.h"

namespace Dune {

const char *originalLanguageName(uint language);

/** Per-game equivalents of the original's text and audio arguments. */
/** Whether the DOS CD of this game shows text before the player has chosen ScummVM's "subtitles". */
bool textByDefault(const Common::String &domain);

class OriginalOptionsWidget : public GUI::OptionsContainerWidget {
public:
	OriginalOptionsWidget(GUI::GuiObject *boss, const Common::String &name, const Common::String &domain, bool amiga = false);
	~OriginalOptionsWidget() override;
	void load() override;
	bool save() override;

private:
	void defineLayout(GUI::ThemeEval &layouts, const Common::String &layoutName,
		const Common::String &overlayedLayout) const override;
	GUI::PopUpWidget *_language;
	GUI::CheckboxWidget *_music;
	GUI::CheckboxWidget *_sound;
	GUI::CheckboxWidget *_balloons; ///< the DOS CD only
	GUI::CheckboxWidget *_leto;
	GUI::CheckboxWidget *_celimyn;
	GUI::CheckboxWidget *_chani; ///< DOS only; null on the Amiga
	bool _setSubtitlesDefault;
};

} // namespace Dune

#endif
