#!/usr/bin/env python3
"""Opt-in language-independent voice subtitle synchronization for OpenMW 0.51.
Adapted from KR15 patch 0012. Exact source anchors and idempotence checks.
"""
from pathlib import Path
import sys

MARKER = "OPENMW_ANDROID_051_VOICE_SUBTITLES"
MARKER_FILE = "apps/openmw/mwgui/messagebox.cpp"

EDITS = {
    'apps/openmw/mwbase/soundmanager.hpp': [
        (
'''#ifndef GAME_MWBASE_SOUNDMANAGER_H
#define GAME_MWBASE_SOUNDMANAGER_H

#include <memory>
#include <set>
#include <string>
''',
'''#ifndef GAME_MWBASE_SOUNDMANAGER_H
#define GAME_MWBASE_SOUNDMANAGER_H

#include <cstdint>
#include <memory>
#include <set>
#include <string>
''',
        ),
        (
'''        virtual bool sayActive(const MWWorld::ConstPtr& reference = MWWorld::ConstPtr()) const = 0;
        ///< Is actor not speaking?

        virtual bool sayDone(const MWWorld::ConstPtr& reference = MWWorld::ConstPtr()) const = 0;
        ///< For scripting backward compatibility

''',
'''        virtual bool sayActive(const MWWorld::ConstPtr& reference = MWWorld::ConstPtr()) const = 0;
        ///< Is actor not speaking?

        // A nonzero ID identifies a particular utterance, not the actor.
        virtual std::uint64_t getSaySoundId(const MWWorld::ConstPtr&) const { return 0; }
        virtual bool isSaySoundPlaying(std::uint64_t) const { return false; }

        virtual bool sayDone(const MWWorld::ConstPtr& reference = MWWorld::ConstPtr()) const = 0;
        ///< For scripting backward compatibility

''',
        ),
    ],
    'apps/openmw/mwbase/windowmanager.hpp': [
        (
'''        virtual void messageBox(std::string_view message,
            enum MWGui::ShowInDialogueMode showInDialogueMode = MWGui::ShowInDialogueMode_IfPossible)
            = 0;
        /// Puts message into a queue to show on the next update. Thread safe alternative for messageBox.
        virtual void scheduleMessageBox(std::string message,
            enum MWGui::ShowInDialogueMode showInDialogueMode = MWGui::ShowInDialogueMode_IfPossible)
''',
'''        virtual void messageBox(std::string_view message,
            enum MWGui::ShowInDialogueMode showInDialogueMode = MWGui::ShowInDialogueMode_IfPossible)
            = 0;
        // Default implementations retain the ordinary timed message.
        virtual void voiceSubtitle(std::string_view message, std::uint64_t) { messageBox(message); }
        /// Puts message into a queue to show on the next update. Thread safe alternative for messageBox.
        virtual void scheduleMessageBox(std::string message,
            enum MWGui::ShowInDialogueMode showInDialogueMode = MWGui::ShowInDialogueMode_IfPossible)
''',
        ),
    ],
    'apps/openmw/mwdialogue/dialoguemanagerimp.cpp': [
        (
'''#include <components/compiler/scriptparser.hpp>

#include <components/interpreter/defines.hpp>
#include <components/interpreter/interpreter.hpp>

#include <components/misc/resourcehelpers.hpp>
''',
'''#include <components/compiler/scriptparser.hpp>

#include <components/interpreter/defines.hpp>
#include "../mwgui/voicesubtitles.hpp"
#include <components/interpreter/interpreter.hpp>

#include <components/misc/resourcehelpers.hpp>
''',
        ),
        (
'''        if (info != nullptr)
        {
            MWBase::WindowManager* winMgr = MWBase::Environment::get().getWindowManager();
            if (Settings::gui().mSubtitles)
                winMgr->messageBox(info->mResponse);
            if (!info->mSound.empty())
                sndMgr->say(actor, Misc::ResourceHelpers::correctSoundPath(VFS::Path::Normalized(info->mSound)));
            if (!info->mResultScript.empty())
                executeScript(info->mResultScript, actor);
            MWBase::Environment::get().getLuaManager()->onDialogueResponse(actor, *info, *dial);
''',
'''        if (info != nullptr)
        {
            MWBase::WindowManager* winMgr = MWBase::Environment::get().getWindowManager();
            const bool sync = Settings::gui().mSubtitles && MWGui::VoiceSubtitles::enabled();
            const auto previous = sync ? sndMgr->getSaySoundId(actor) : 0;
            if (Settings::gui().mSubtitles && !sync)
                winMgr->messageBox(info->mResponse);
            if (!info->mSound.empty())
                sndMgr->say(actor, Misc::ResourceHelpers::correctSoundPath(VFS::Path::Normalized(info->mSound)));
            if (sync)
                winMgr->voiceSubtitle(
                    MWGui::VoiceSubtitles::plainDialogueCaption(info->mResponse, mTranslationDataStorage),
                    MWGui::VoiceSubtitles::newSpeechId(previous, sndMgr->getSaySoundId(actor)));
            if (!info->mResultScript.empty())
                executeScript(info->mResultScript, actor);
            MWBase::Environment::get().getLuaManager()->onDialogueResponse(actor, *info, *dial);
''',
        ),
    ],
    'apps/openmw/mwsound/soundmanagerimp.cpp': [
        (
'''        if (!sound)
            return;

        mSaySoundsQueue.emplace(ptr.mRef, SaySound{ ptr.mCell, std::move(sound) });
    }

    float SoundManager::getSaySoundLoudness(const MWWorld::ConstPtr& ptr) const
''',
'''        if (!sound)
            return;

        mSaySoundsQueue.emplace(ptr.mRef, SaySound{ ptr.mCell, std::move(sound), mNextSaySoundId++ });
    }

    float SoundManager::getSaySoundLoudness(const MWWorld::ConstPtr& ptr) const
''',
        ),
        (
'''        if (!sound)
            return;

        mActiveSaySounds.emplace(nullptr, SaySound{ nullptr, std::move(sound) });
    }

    bool SoundManager::sayDone(const MWWorld::ConstPtr& ptr) const
''',
'''        if (!sound)
            return;

        mActiveSaySounds.emplace(nullptr, SaySound{ nullptr, std::move(sound), mNextSaySoundId++ });
    }

    bool SoundManager::sayDone(const MWWorld::ConstPtr& ptr) const
''',
        ),
        (
'''            return false;
        }

        return false;
    }

''',
'''            return false;
        }

        return false;
    }

    std::uint64_t SoundManager::getSaySoundId(const MWWorld::ConstPtr& ptr) const
    {
        const auto queued = mSaySoundsQueue.find(ptr.mRef);
        if (queued != mSaySoundsQueue.end() && mOutput->isStreamPlaying(queued->second.mStream.get()))
            return queued->second.mId;
        const auto active = mActiveSaySounds.find(ptr.mRef);
        if (active != mActiveSaySounds.end() && mOutput->isStreamPlaying(active->second.mStream.get()))
            return active->second.mId;
        return 0;
    }

    bool SoundManager::isSaySoundPlaying(std::uint64_t id) const
    {
        if (!id)
            return false;
        for (const auto& [actor, sound] : mSaySoundsQueue)
            if (sound.mId == id)
                return mOutput->isStreamPlaying(sound.mStream.get());
        for (const auto& [actor, sound] : mActiveSaySounds)
            if (sound.mId == id)
                return mOutput->isStreamPlaying(sound.mStream.get());
        return false;
    }

''',
        ),
    ],
    'apps/openmw/mwsound/soundmanagerimp.hpp': [
        (
'''        {
            const MWWorld::CellStore* mCell;
            StreamPtr mStream;
        };

        typedef std::map<const MWWorld::LiveCellRefBase*, SaySound> SaySoundMap;
        SaySoundMap mSaySoundsQueue;
        SaySoundMap mActiveSaySounds;

        typedef std::vector<StreamPtr> TrackList;
        TrackList mActiveTracks;
''',
'''        {
            const MWWorld::CellStore* mCell;
            StreamPtr mStream;
            std::uint64_t mId;
        };

        typedef std::map<const MWWorld::LiveCellRefBase*, SaySound> SaySoundMap;
        SaySoundMap mSaySoundsQueue;
        SaySoundMap mActiveSaySounds;
        std::uint64_t mNextSaySoundId = 1;

        typedef std::vector<StreamPtr> TrackList;
        TrackList mActiveTracks;
''',
        ),
        (
'''
        bool sayActive(const MWWorld::ConstPtr& reference = MWWorld::ConstPtr()) const override;
        ///< Is actor not speaking?

        bool sayDone(const MWWorld::ConstPtr& reference = MWWorld::ConstPtr()) const override;
        ///< For scripting backward compatibility
''',
'''
        bool sayActive(const MWWorld::ConstPtr& reference = MWWorld::ConstPtr()) const override;
        ///< Is actor not speaking?
        std::uint64_t getSaySoundId(const MWWorld::ConstPtr& ptr) const override;
        bool isSaySoundPlaying(std::uint64_t id) const override;

        bool sayDone(const MWWorld::ConstPtr& reference = MWWorld::ConstPtr()) const override;
        ///< For scripting backward compatibility
''',
        ),
    ],
    'apps/openmw/mwgui/messagebox.cpp': [
        (
'''#include "messagebox.hpp"

#include <MyGUI_Button.h>
#include <MyGUI_EditBox.h>
''',
'''#include "messagebox.hpp"
#include "voicesubtitles.hpp"

#include <MyGUI_Button.h>
#include <MyGUI_EditBox.h>
''',
        ),
        (
'''
#include "../mwbase/environment.hpp"
#include "../mwbase/inputmanager.hpp"
#include "../mwbase/windowmanager.hpp"

namespace MWGui
''',
'''
#include "../mwbase/environment.hpp"
#include "../mwbase/inputmanager.hpp"
#include "../mwbase/soundmanager.hpp"
#include "../mwbase/windowmanager.hpp"

namespace MWGui
''',
        ),
        (
'''        for (auto it = mMessageBoxes.begin(); it != mMessageBoxes.end();)
        {
            (*it)->mCurrentTime += frameDuration;
            if ((*it)->mCurrentTime >= (*it)->mMaxTime && it->get() != mStaticMessageBox)
            {
                it = mMessageBoxes.erase(it);
            }
''',
'''        for (auto it = mMessageBoxes.begin(); it != mMessageBoxes.end();)
        {
            (*it)->mCurrentTime += frameDuration;
            // OPENMW_ANDROID_051_VOICE_SUBTITLES
            const auto speechId = (*it)->mSpeechId;
            const bool playing = speechId != 0
                && MWBase::Environment::get().getSoundManager()->isSaySoundPlaying(speechId);
            if (VoiceSubtitles::expired((*it)->mCurrentTime, (*it)->mMaxTime, speechId, playing)
                && it->get() != mStaticMessageBox)
            {
                it = mMessageBoxes.erase(it);
            }
''',
        ),
        (
'''        }
    }

    void MessageBoxManager::createMessageBox(std::string_view message, bool stat)
    {
        auto box = std::make_unique<MessageBox>(*this, message);
        box->mCurrentTime = 0;
        auto realMessage = MyGUI::LanguageManager::getInstance().replaceTags({ message.data(), message.size() });
        box->mMaxTime = realMessage.length() * mMessageBoxSpeed;

        if (stat)
            mStaticMessageBox = box.get();
''',
'''        }
    }

    void MessageBoxManager::createMessageBox(std::string_view message, bool stat, std::uint64_t speechId)
    {
        auto box = std::make_unique<MessageBox>(*this, message);
        box->mCurrentTime = 0;
        auto realMessage = MyGUI::LanguageManager::getInstance().replaceTags({ message.data(), message.size() });
        box->mMaxTime = realMessage.length() * mMessageBoxSpeed;
        box->mSpeechId = stat ? 0 : speechId;

        if (stat)
            mStaticMessageBox = box.get();
''',
        ),
        (
'''
        mMessageBoxes.push_back(std::move(box));

        if (mMessageBoxes.size() > 3)
        {
            mMessageBoxes.erase(mMessageBoxes.begin());
        }

        int height = 0;
''',
'''
        mMessageBoxes.push_back(std::move(box));

        const auto overflow = VoiceSubtitles::overflowCandidate(mMessageBoxes, stat ? 0 : speechId,
            [](const auto& candidate) { return candidate->mSpeechId; });
        if (overflow != mMessageBoxes.end())
        {
            if (overflow->get() == mStaticMessageBox)
                mStaticMessageBox = nullptr;
            mMessageBoxes.erase(overflow);
        }

        int height = 0;
''',
        ),
    ],
    'apps/openmw/mwgui/messagebox.hpp': [
        (
'''#ifndef MWGUI_MESSAGE_BOX_H
#define MWGUI_MESSAGE_BOX_H

#include <memory>

#include "windowbase.hpp"
''',
'''#ifndef MWGUI_MESSAGE_BOX_H
#define MWGUI_MESSAGE_BOX_H

#include <cstdint>
#include <memory>

#include "windowbase.hpp"
''',
        ),
        (
'''        MessageBoxManager(float timePerChar);
        ~MessageBoxManager();
        void onFrame(float frameDuration);
        void createMessageBox(std::string_view message, bool stat = false);
        void removeStaticMessageBox();
        bool createInteractiveMessageBox(std::string_view message, const std::vector<std::string>& buttons,
            bool immediate = false, int defaultFocus = -1);
''',
'''        MessageBoxManager(float timePerChar);
        ~MessageBoxManager();
        void onFrame(float frameDuration);
        void createMessageBox(std::string_view message, bool stat = false, std::uint64_t speechId = 0);
        void removeStaticMessageBox();
        bool createInteractiveMessageBox(std::string_view message, const std::vector<std::string>& buttons,
            bool immediate = false, int defaultFocus = -1);
''',
        ),
        (
'''
        float mCurrentTime;
        float mMaxTime;

    protected:
        MessageBoxManager& mMessageBoxManager;
''',
'''
        float mCurrentTime;
        float mMaxTime;
        std::uint64_t mSpeechId = 0;

    protected:
        MessageBoxManager& mMessageBoxManager;
''',
        ),
    ],
    'apps/openmw/mwgui/windowmanagerimp.cpp': [
        (
'''        {
            mMessageBoxManager->createMessageBox(message);
        }
    }

    void WindowManager::scheduleMessageBox(std::string message, enum MWGui::ShowInDialogueMode showInDialogueMode)
''',
'''        {
            mMessageBoxManager->createMessageBox(message);
        }
    }

    void WindowManager::voiceSubtitle(std::string_view message, std::uint64_t speechId)
    {
        if (message.empty())
            return;
        if (getMode() == GM_Dialogue || speechId == 0)
            messageBox(message);
        else
            mMessageBoxManager->createMessageBox(message, false, speechId);
    }

    void WindowManager::scheduleMessageBox(std::string message, enum MWGui::ShowInDialogueMode showInDialogueMode)
''',
        ),
    ],
    'apps/openmw/mwgui/windowmanagerimp.hpp': [
        (
'''
        void messageBox(std::string_view message,
            enum MWGui::ShowInDialogueMode showInDialogueMode = MWGui::ShowInDialogueMode_IfPossible) override;
        void scheduleMessageBox(std::string message,
            enum MWGui::ShowInDialogueMode showInDialogueMode = MWGui::ShowInDialogueMode_IfPossible) override;
        void staticMessageBox(std::string_view message) override;
''',
'''
        void messageBox(std::string_view message,
            enum MWGui::ShowInDialogueMode showInDialogueMode = MWGui::ShowInDialogueMode_IfPossible) override;
        void voiceSubtitle(std::string_view message, std::uint64_t speechId) override;
        void scheduleMessageBox(std::string message,
            enum MWGui::ShowInDialogueMode showInDialogueMode = MWGui::ShowInDialogueMode_IfPossible) override;
        void staticMessageBox(std::string_view message) override;
''',
        ),
    ],
    'apps/openmw/mwscript/soundextensions.cpp': [
        (
'''#include "../mwbase/environment.hpp"
#include "../mwbase/soundmanager.hpp"
#include "../mwbase/world.hpp"

#include "../mwworld/class.hpp"
#include "../mwworld/inventorystore.hpp"
''',
'''#include "../mwbase/environment.hpp"
#include "../mwbase/soundmanager.hpp"
#include "../mwbase/world.hpp"
#include "../mwbase/windowmanager.hpp"

#include "../mwgui/voicesubtitles.hpp"

#include "../mwworld/class.hpp"
#include "../mwworld/inventorystore.hpp"
''',
        ),
        (
'''                std::string_view text = runtime.getStringLiteral(runtime[0].mInteger);
                runtime.pop();

                MWBase::Environment::get().getSoundManager()->say(ptr, Misc::ResourceHelpers::correctSoundPath(file));

                if (Settings::gui().mSubtitles)
                    context.messageBox(text);
            }
        };
''',
'''                std::string_view text = runtime.getStringLiteral(runtime[0].mInteger);
                runtime.pop();

                // getSoundManager() returns a NotNullPtr, not a raw pointer.
                const auto soundManager = MWBase::Environment::get().getSoundManager();
                const bool sync = Settings::gui().mSubtitles && MWGui::VoiceSubtitles::enabled();
                const auto previous = sync ? soundManager->getSaySoundId(ptr) : 0;
                soundManager->say(ptr, Misc::ResourceHelpers::correctSoundPath(file));

                if (sync)
                    MWBase::Environment::get().getWindowManager()->voiceSubtitle(
                        text, MWGui::VoiceSubtitles::newSpeechId(previous, soundManager->getSaySoundId(ptr)));
                else if (Settings::gui().mSubtitles)
                    context.messageBox(text);
            }
        };
''',
        ),
    ],
}

NEW_FILES = {
    'apps/openmw/mwgui/voicesubtitles.hpp': '''#pragma once

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <string_view>

#include "../mwdialogue/keywordsearch.hpp"

namespace MWGui::VoiceSubtitles
{
    inline bool isEnabled(const char* value)
    {
        return value && std::string_view(value) == "1";
    }

    // This language-independent option is read at use time. The launcher
    // should set it before starting the engine and keep it stable.
    inline bool enabled()
    {
        return isEnabled(std::getenv("OPENMW_SYNC_VOICE_SUBTITLES"));
    }

    inline std::uint64_t newSpeechId(std::uint64_t previous, std::uint64_t current)
    {
        return current != previous ? current : 0;
    }

    // A synced caption stays while its voice plays, but never disappears earlier
    // than the stock timed message would (a short clip with a long translation).
    inline bool expired(float elapsed, float timeout, std::uint64_t speechId, bool playing)
    {
        return elapsed >= timeout && !(speechId && playing);
    }

    // NPC dialogue can contain explicit hyperlink markup. Reuse the engine's
    // own display names instead of applying any Korean-specific substitutions.
    // This function is not applied to arbitrary script Say strings.
    inline std::string plainDialogueCaption(const std::string& text, const Translation::Storage& storage)
    {
        MWDialogue::KeywordSearch search;
        const auto matches = search.parseHyperText(text, storage);
        std::string result;
        auto pos = text.cbegin();
        for (const auto& match : matches)
        {
            if (!match.mExplicit)
                continue;
            result.append(pos, match.mBeg);
            result.append(match.getDisplayName());
            pos = match.mEnd;
        }
        result.append(pos, text.cend());
        return result;
    }

    // Keep stock's three ordinary messages and allow up to three separate
    // synchronized captions. Neither class can evict the other class.
    template <class Container, class Id>
    auto overflowCandidate(Container& messages, std::uint64_t speechId, Id getId)
    {
        const auto sameKind = [&](const auto& message) {
            return (getId(message) != 0) == (speechId != 0);
        };
        if (std::count_if(messages.begin(), messages.end(), sameKind) > 3)
            return std::find_if(messages.begin(), messages.end(), sameKind);
        return messages.end();
    }
}
''',
}


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply-android-voice-subtitles.py <openmw-source-dir>")
    root = Path(sys.argv[1])
    marker_file = root / MARKER_FILE
    sources = {name: (root / name).read_text(encoding="utf-8") for name in EDITS}
    if MARKER in sources[MARKER_FILE]:
        if not all(new in sources[name] for name, edits in EDITS.items() for _, new in edits):
            raise SystemExit("Incomplete or conflicting Voice subtitle patch")
        for name, new in NEW_FILES.items():
            path = root / name
            if not path.is_file() or path.read_text(encoding="utf-8") != new:
                raise SystemExit(f"Missing or conflicting Voice subtitle helper: {name}")
        print("Voice subtitle patch already applied.")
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
    print("Applied opt-in voice subtitle synchronization.")


if __name__ == "__main__":
    main()
