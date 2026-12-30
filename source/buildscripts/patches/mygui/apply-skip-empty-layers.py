#!/usr/bin/env python3
"""MyGUI 3.4.3: layer nodes that draw nothing are not visited in every frame.

A layer node that drew nothing in the last pass, together with its child nodes, is
skipped until one of its render items changes. Most windows of OpenMW are hidden most
of the time. A render item that is not out of date is not rebuilt by the original
either, so an empty node without a change stays empty.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-skip-empty-layers.py <mygui-source-dir>")

ENGINE = Path(sys.argv[1]) / "MyGUIEngine"
MARKER = "OPENMW_ANDROID_MYGUI_SKIP_EMPTY_LAYERS"
files = {}


def edit(name, *subs):
    path = ENGINE / name
    if not path.is_file():
        raise SystemExit(f"missing expected MyGUI 3.4.3 source file: {path}")
    raw = path.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    for old, new, count in subs:
        if text.count(old) != count:
            raise SystemExit(f"{name}: expected {count} anchor(s), found {text.count(old)}: {old.strip()[:70]}")
        text = text.replace(old, new)
    files[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text


if MARKER in (ENGINE / "src/MyGUI_LayerNode.cpp").read_text(encoding="utf-8"):
    print("MyGUI empty layers patch is already applied.")
    raise SystemExit(0)

edit("include/MyGUI_RenderItem.h",
 ("\tusing DrawItemInfo = std::pair<ISubWidget*, size_t>;\n",
  "\tclass LayerNode;\n\n\tusing DrawItemInfo = std::pair<ISubWidget*, size_t>;\n", 1),
 ("\t\tRenderItem();\n", "\t\texplicit RenderItem(LayerNode* _node);\n", 1),
 ("\tprivate:\n\t\tITexture* mTexture{nullptr};\n", "\tprivate:\n\t\tLayerNode* mNode;\n\t\tITexture* mTexture{nullptr};\n", 1))

edit("src/MyGUI_RenderItem.cpp",
 ("\tRenderItem::RenderItem()\n", "\tRenderItem::RenderItem(LayerNode* _node) :\n\t\tmNode(_node)\n", 1),
 ("\t\tmOutOfDate = true;\n\t}\n\n\tbool RenderItem::isOutOfDate() const\n",
  "\t\tmOutOfDate = true;\n\t\tmNode->contentChanged();\n\t}\n\n\tbool RenderItem::isOutOfDate() const\n", 1),
 ("\t\t\t\tmOutOfDate = true;\n\n\t\t\t\tmVertexBuffer->setVertexCount(mNeedVertexCount);\n",
  "\t\t\t\toutOfDate();\n\n\t\t\t\tmVertexBuffer->setVertexCount(mNeedVertexCount);\n", 1),
 ("\t\tmNeedVertexCount += _count;\n\t\tmOutOfDate = true;\n", "\t\tmNeedVertexCount += _count;\n\t\toutOfDate();\n", 1),
 ("\t\t\t\t\titem.second = _count;\n\t\t\t\t\tmOutOfDate = true;\n", "\t\t\t\t\titem.second = _count;\n\t\t\t\t\toutOfDate();\n", 1))

edit("include/MyGUI_LayerNode.h",
 ("\t\tbool isOutOfDate() const;\n", "\t\tbool isOutOfDate() const;\n\n\t\t// a render item of this node has to be updated\n\t\tvoid contentChanged();\n", 1),
 ("\t\tbool mOutOfDateCompression{false};\n",
  "\t\tbool mOutOfDateCompression{false};\n\t\t// the last pass drew nothing, here and in the child nodes, and nothing changed since then\n\t\tbool mDrawsNothing{false};\n", 1))

edit("src/MyGUI_LayerNode.cpp",
 ("#include \"MyGUI_ISubWidgetText.h\"\n", '''#include "MyGUI_ISubWidgetText.h"

#include <algorithm>
''', 1),
 ("\t\tif (mOutOfDateCompression)\n",
  "\t\t// OPENMW_ANDROID_MYGUI_SKIP_EMPTY_LAYERS\n\t\tif (mDrawsNothing && !_update && !mOutOfDateCompression)\n\t\t{\n\t\t\tmOutOfDate = false;\n\t\t\treturn;\n\t\t}\n\n\t\tif (mOutOfDateCompression)\n", 1),
 ("\t\t\tchildItem->renderToTarget(_target, _update);\n\n\t\tmOutOfDate = false;\n",
'''			childItem->renderToTarget(_target, _update);

		mOutOfDate = false;

		auto isEmpty = [](const RenderItem* _item)
		{ return _item->getTexture() == nullptr || (_item->getVertexCount() == 0 && !_item->isOutOfDate()); };
		mDrawsNothing = std::all_of(mFirstRenderItems.begin(), mFirstRenderItems.end(), isEmpty) &&
			std::all_of(mSecondRenderItems.begin(), mSecondRenderItems.end(), isEmpty) &&
			std::all_of(
				mChildItems.begin(),
				mChildItems.end(),
				[](const ILayerNode* _node) { return static_cast<const LayerNode*>(_node)->mDrawsNothing; });
''', 1),
 ("\t\t\titem = addToRenderItemSecondQueue(_texture, _manualRender);\n",
  "\t\t\titem = addToRenderItemSecondQueue(_texture, _manualRender);\n\n\t\tcontentChanged();\n", 1),
 ("new RenderItem()", "new RenderItem(this)", 3),
 ("\tfloat LayerNode::getNodeDepth() const\n",
'''	void LayerNode::contentChanged()
	{
		for (LayerNode* node = this; node != nullptr; node = static_cast<LayerNode*>(node->mParent))
			node->mDrawsNothing = false;
	}

	float LayerNode::getNodeDepth() const
''', 1))

for path, text in files.items():
    path.write_bytes(text.encode("utf-8"))
print("Applied the MyGUI empty layers patch.")
