#!/usr/bin/env python3
"""Port optional UTF-8 SRT video subtitles to OpenMW 0.52.
Derived from the KR15 video patch; validates exact anchors and is idempotent.
"""
from pathlib import Path
import sys

MARKER = "OPENMW_ANDROID_052_VIDEO_SUBTITLES"
MARKER_FILE = "apps/openmw/mwgui/videowidget.cpp"

EDITS = {
    'apps/openmw/mwgui/videowidget.cpp': [
        (
'''
#include <osg-ffmpeg-videoplayer/videoplayer.hpp>

#include <MyGUI_RenderManager.h>

#include <osg/Texture2D>

''',
'''
#include <osg-ffmpeg-videoplayer/videoplayer.hpp>

#include <algorithm>
#include <string_view>

#include <MyGUI_RenderManager.h>
#include <MyGUI_TextBox.h>
#include <MyGUI_TextIterator.h>

#include <osg/Texture2D>

''',
        ),
        (
'''
namespace MWGui
{

    VideoWidget::VideoWidget()
        : mVFS(nullptr)
    {
        mPlayer = std::make_unique<Video::VideoPlayer>();
        setNeedKeyFocus(true);
    }

    VideoWidget::~VideoWidget() = default;
''',
'''
namespace MWGui
{
    // OPENMW_ANDROID_052_VIDEO_SUBTITLES

    VideoWidget::VideoWidget()
        : mVFS(nullptr)
        , mSubtitleShadow(nullptr)
        , mSubtitleText(nullptr)
        , mGuiThread(std::this_thread::get_id())
    {
        mPlayer = std::make_unique<Video::VideoPlayer>();
        setNeedKeyFocus(true);
    }

    void VideoWidget::createSubtitleWidgets()
    {
        if (mSubtitleText)
            return;
        mSubtitleShadow = createWidget<MyGUI::TextBox>("SandText", MyGUI::IntCoord(), MyGUI::Align::Default);
        mSubtitleText = createWidget<MyGUI::TextBox>("SandText", MyGUI::IntCoord(), MyGUI::Align::Default);
        for (MyGUI::TextBox* text : { mSubtitleShadow, mSubtitleText })
        {
            text->setNeedMouseFocus(false);
            text->setNeedKeyFocus(false);
            text->setTextAlign(MyGUI::Align::HCenter | MyGUI::Align::Bottom);
            text->getSubWidgetText()->setWordWrap(true);
            text->setVisible(false);
        }
        mSubtitleShadow->setTextColour(MyGUI::Colour::Black);
        mSubtitleText->setTextColour(MyGUI::Colour::White);
    }

    VideoWidget::~VideoWidget() = default;
''',
        ),
        (
'''
    void VideoWidget::playVideo(const std::string& video)
    {
        mPlayer->setAudioFactory(new MWSound::MovieAudioFactory());

        Files::IStreamPtr videoStream;
''',
'''
    void VideoWidget::playVideo(const std::string& video)
    {
        mSubtitles.clear();
        setSubtitleCaption({});
        mPlayer->setAudioFactory(new MWSound::MovieAudioFactory());

        Files::IStreamPtr videoStream;
''',
        ),
        (
'''        }

        mPlayer->playVideo(std::move(videoStream), video);

        osg::ref_ptr<osg::Texture2D> texture = mPlayer->getVideoTexture();
        if (!texture)
''',
'''        }

        mPlayer->playVideo(std::move(videoStream), video);
        loadSubtitles(video);

        osg::ref_ptr<osg::Texture2D> texture = mPlayer->getVideoTexture();
        if (!texture)
''',
        ),
        (
'''
    bool VideoWidget::update()
    {
        return mPlayer->update();
    }

    void VideoWidget::commitFrame()
    {
        mPlayer->commitFrame();
    }

    void VideoWidget::stop()
    {
        mPlayer->close();
    }

    void VideoWidget::pause()
''',
'''
    bool VideoWidget::update()
    {
        const bool playing = mPlayer->update();
        if (playing && !mSubtitles.empty())
            updateSubtitle();
        else
            setSubtitleCaption({});
        return playing;
    }

    void VideoWidget::commitFrame()
    {
        mPlayer->commitFrame();
    }

    void VideoWidget::stop()
    {
        setSubtitleCaption({});
        mSubtitles.clear();
        mPlayer->close();
    }

    void VideoWidget::loadSubtitles(const std::string& video)
    {
        mSubtitles.clear();
        setSubtitleCaption({});

        const std::size_t dot = video.find_last_of('.');
        if (dot == std::string::npos)
            return;

        // The main menu background video plays on its own thread, and MyGUI
        // widgets may only change on the GUI thread: no subtitles there.
        if (std::this_thread::get_id() != mGuiThread)
            return;

        const std::string subtitlePath = video.substr(0, dot) + ".srt";
        // find() returns nullptr for a video without subtitles instead of throwing.
        const VFS::Path::Normalized subtitleFile(subtitlePath);
        Files::IStreamPtr subtitleStream = mVFS->find(subtitleFile);
        if (!subtitleStream)
            return;

        mSubtitles = VideoSubtitles::readSrt(*subtitleStream);
        if (!mSubtitles.empty())
        {
            createSubtitleWidgets();
            layoutSubtitle();
            Log(Debug::Info) << "Loaded " << mSubtitles.size() << " subtitles from " << subtitlePath;
        }
    }

    void VideoWidget::updateSubtitle()
    {
        setSubtitleCaption(VideoSubtitles::captionAt(mSubtitles, mPlayer->getCurrentTime()));
    }

    void VideoWidget::setSubtitleCaption(std::string_view caption)
    {
        // Called every frame while a subtitled video plays: compare before copying.
        if (!mSubtitleText || !mSubtitleShadow || caption == mSubtitleCaption)
            return;

        mSubtitleCaption = caption;
        const bool visible = !caption.empty();
        // "#" would start a MyGUI colour tag; show the text as written.
        const MyGUI::UString shown = MyGUI::TextIterator::toTagsString(MyGUI::UString(mSubtitleCaption));
        mSubtitleShadow->setCaption(shown);
        mSubtitleText->setCaption(shown);
        mSubtitleShadow->setVisible(visible);
        mSubtitleText->setVisible(visible);
    }

    void VideoWidget::layoutSubtitle()
    {
        if (!mSubtitleText || !mSubtitleShadow)
            return;

        const int width = getWidth();
        const int height = getHeight();
        const int marginX = std::max(12, width / 16);
        const int marginBottom = std::max(10, height / 24);
        const int boxHeight = std::max(50, height / 4);
        const int boxTop = std::max(0, height - marginBottom - boxHeight);
        const int boxWidth = std::max(1, width - marginX * 2);
        const int shadowOffset = std::max(1, height / 360);
        const unsigned int fontHeight = static_cast<unsigned int>(std::clamp(height / 24, 18, 48));

        mSubtitleShadow->setCoord(
            marginX + shadowOffset, boxTop + shadowOffset, boxWidth, boxHeight);
        mSubtitleText->setCoord(marginX, boxTop, boxWidth, boxHeight);
        mSubtitleShadow->setFontHeight(fontHeight);
        mSubtitleText->setFontHeight(fontHeight);
    }

    void VideoWidget::pause()
''',
        ),
        (
'''        }
        else
            setCoord(0, 0, screenSize.width, screenSize.height);
    }

}
''',
'''        }
        else
            setCoord(0, 0, screenSize.width, screenSize.height);

        layoutSubtitle();
    }

}
''',
        ),
    ],
    'apps/openmw/mwgui/videowidget.hpp': [
        (
'''#define OPENMW_MWGUI_VIDEOWIDGET_H

#include <memory>

#include <MyGUI_Widget.h>

namespace Video
{
''',
'''#define OPENMW_MWGUI_VIDEOWIDGET_H

#include <memory>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

#include <MyGUI_Widget.h>

#include "videosubtitles.hpp"

namespace Video
{
''',
        ),
        (
'''namespace VFS
{
    class Manager;
}

namespace MWGui
''',
'''namespace VFS
{
    class Manager;
}

namespace MyGUI
{
    class TextBox;
}

namespace MWGui
''',
        ),
        (
'''        void autoResize(bool stretch);

    private:
        const VFS::Manager* mVFS;
        std::unique_ptr<MyGUI::ITexture> mTexture;
        std::unique_ptr<Video::VideoPlayer> mPlayer;
    };

}
''',
'''        void autoResize(bool stretch);

    private:
        void loadSubtitles(const std::string& video);
        void createSubtitleWidgets();
        void updateSubtitle();
        void setSubtitleCaption(std::string_view caption);
        void layoutSubtitle();

        const VFS::Manager* mVFS;
        std::unique_ptr<MyGUI::ITexture> mTexture;
        std::unique_ptr<Video::VideoPlayer> mPlayer;
        MyGUI::TextBox* mSubtitleShadow;
        MyGUI::TextBox* mSubtitleText;
        std::vector<VideoSubtitles::Cue> mSubtitles;
        std::string mSubtitleCaption;
        std::thread::id mGuiThread;
    };

}
''',
        ),
    ],
}

NEW_FILES = {
    'apps/openmw/mwgui/videosubtitles.hpp': '#pragma once\n\n#include <charconv>\n#include <cstdint>\n#include <istream>\n#include <optional>\n#include <string>\n#include <string_view>\n#include <utility>\n#include <vector>\n\nnamespace MWGui::VideoSubtitles\n{\n    struct Cue\n    {\n        double mStart;\n        double mEnd;\n        std::string mText;\n    };\n\n    inline std::string_view trim(std::string_view value)\n    {\n        const auto first = value.find_first_not_of(" \\t\\r");\n        if (first == std::string_view::npos)\n            return {};\n        return value.substr(first, value.find_last_not_of(" \\t\\r") - first + 1);\n    }\n\n    inline std::optional<unsigned> number(std::string_view value)\n    {\n        if (value.empty())\n            return std::nullopt;\n        unsigned n = 0;\n        const auto result = std::from_chars(value.data(), value.data() + value.size(), n);\n        if (result.ec != std::errc() || result.ptr != value.data() + value.size())\n            return std::nullopt;\n        return n;\n    }\n\n    inline std::optional<double> parseTime(std::string_view value)\n    {\n        value = trim(value);\n        const auto first = value.find(\':\');\n        if (first == std::string_view::npos)\n            return std::nullopt;\n        const auto second = value.find(\':\', first + 1);\n        if (second == std::string_view::npos)\n            return std::nullopt;\n        const auto separator = value.find_first_of(",.", second + 1);\n        if (separator == std::string_view::npos || second - first != 3\n            || separator - second != 3 || value.size() - separator != 4)\n            return std::nullopt;\n        const auto hours = number(value.substr(0, first));\n        const auto minutes = number(value.substr(first + 1, 2));\n        const auto seconds = number(value.substr(second + 1, 2));\n        const auto millis = number(value.substr(separator + 1));\n        if (!hours || !minutes || !seconds || !millis\n            || *minutes >= 60 || *seconds >= 60 || *millis >= 1000)\n            return std::nullopt;\n        return *hours * 3600.0 + *minutes * 60.0 + *seconds + *millis / 1000.0;\n    }\n\n    inline bool validUtf8(std::string_view text)\n    {\n        for (std::size_t i = 0; i < text.size();)\n        {\n            const auto first = static_cast<unsigned char>(text[i++]);\n            if (first == 0)\n                return false;\n            if (first < 0x80)\n                continue;\n            unsigned count, codepoint, minimum;\n            if (first >= 0xc2 && first <= 0xdf)\n            {\n                count = 1; codepoint = first & 0x1f; minimum = 0x80;\n            }\n            else if (first >= 0xe0 && first <= 0xef)\n            {\n                count = 2; codepoint = first & 0x0f; minimum = 0x800;\n            }\n            else if (first >= 0xf0 && first <= 0xf4)\n            {\n                count = 3; codepoint = first & 0x07; minimum = 0x10000;\n            }\n            else\n                return false;\n            if (count > text.size() - i)\n                return false;\n            while (count--)\n            {\n                const auto c = static_cast<unsigned char>(text[i++]);\n                if ((c & 0xc0) != 0x80)\n                    return false;\n                codepoint = (codepoint << 6) | (c & 0x3f);\n            }\n            if (codepoint < minimum || codepoint > 0x10ffff || (codepoint >= 0xd800 && codepoint <= 0xdfff))\n                return false;\n        }\n        return true;\n    }\n\n    // Optional UTF-8 BOM, CRLF/LF, numbered or unnumbered cues, and multiline text.\n    // Skip a malformed cue as one block, without affecting the following cue.\n    inline std::vector<Cue> readSrt(std::istream& stream)\n    {\n        std::vector<Cue> result;\n        std::vector<std::string> block;\n        const auto flush = [&] {\n            if (block.empty())\n                return;\n            const std::size_t timeIndex = block.front().find("-->") == std::string::npos ? 1 : 0;\n            if (timeIndex < block.size() && block.size() > timeIndex + 1)\n            {\n                const std::string_view timing = block[timeIndex];\n                const auto arrow = timing.find("-->");\n                if (arrow != std::string_view::npos && (timeIndex == 0 || number(trim(block.front()))))\n                {\n                    const auto start = parseTime(timing.substr(0, arrow));\n                    const auto end = parseTime(timing.substr(arrow + 3));\n                    if (start && end && *start < *end)\n                    {\n                        Cue cue{*start, *end, {}};\n                        for (std::size_t i = timeIndex + 1; i < block.size(); ++i)\n                        {\n                            if (i != timeIndex + 1)\n                                cue.mText += \'\\n\';\n                            cue.mText += block[i];\n                        }\n                        if (validUtf8(cue.mText))\n                            result.push_back(std::move(cue));\n                    }\n                }\n            }\n            block.clear();\n        };\n        std::string line;\n        bool first = true;\n        while (std::getline(stream, line))\n        {\n            if (first)\n            {\n                first = false;\n                if (line.starts_with("\\xef\\xbb\\xbf"))\n                    line.erase(0, 3);\n            }\n            if (!line.empty() && line.back() == \'\\r\')\n                line.pop_back();\n            if (trim(line).empty())\n                flush();\n            else\n                block.push_back(line);\n        }\n        flush();\n        return result;\n    }\n\n    inline std::string_view captionAt(const std::vector<Cue>& cues, double time)\n    {\n        for (const auto& cue : cues)\n            if (time >= cue.mStart && time < cue.mEnd)\n                return cue.mText;\n        return {};\n    }\n}\n',
}


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply-android-video-subtitles.py <openmw-source-dir>")
    root = Path(sys.argv[1])
    marker_file = root / MARKER_FILE
    sources = {name: (root / name).read_text(encoding="utf-8") for name in EDITS}
    if MARKER in sources[MARKER_FILE]:
        if not all(new in sources[name] for name, edits in EDITS.items() for _, new in edits):
            raise SystemExit("Incomplete or conflicting Video subtitle patch")
        for name, new in NEW_FILES.items():
            path = root / name
            if not path.is_file() or path.read_text(encoding="utf-8") != new:
                raise SystemExit(f"Missing or conflicting Video subtitle helper: {name}")
        print("Video subtitle patch already applied.")
        return

    for name in NEW_FILES:
        if (root / name).exists():
            raise SystemExit(f"Conflicting pre-existing file: {name}")
    for name, edits in EDITS.items():
        text = sources[name]
        for old, new in edits:
            count = text.count(old)
            if count != 1:
                raise SystemExit(f"{name}: expected one exact source anchor, found {count}")
            text = text.replace(old, new, 1)
        sources[name] = text

    for name, text in sources.items():
        (root / name).write_text(text, encoding="utf-8", newline="\n")
    for name, text in NEW_FILES.items():
        (root / name).write_text(text, encoding="utf-8", newline="\n")
    print("Applied optional UTF-8 SRT video subtitles.")


if __name__ == "__main__":
    main()
