/*
    Copyright (C) 2018, 2019 Ilya Zhuravlev

    This file is part of OpenMW-Android.

    OpenMW-Android is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    OpenMW-Android is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with OpenMW-Android.  If not, see <https://www.gnu.org/licenses/>.
*/

package ui.activity

import com.libopenmw.openmw.R

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Color
import android.os.Bundle
import android.preference.PreferenceManager
import android.text.InputFilter
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.widget.ArrayAdapter
import android.widget.CheckBox
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.RelativeLayout
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast

import ui.controls.CustomKeys
import ui.controls.Osc
import ui.controls.OscKeyButton
import ui.controls.OscElement
import ui.controls.VIRTUAL_SCREEN_HEIGHT
import ui.controls.VIRTUAL_SCREEN_WIDTH
import utils.Utils.hideAndroidControls

class ConfigureCallback(activity: Activity) : View.OnTouchListener {

    var currentView: View? = null
    private var layout: RelativeLayout = activity.findViewById(R.id.controlsContainer)
    private var origX: Float = 0.0f
    private var origY: Float = 0.0f
    private var startX: Float = 0.0f
    private var startY: Float = 0.0f

    /** Marks [v] as the element the size and opacity buttons change. */
    fun select(v: View?) {
        currentView?.setBackgroundColor(Color.TRANSPARENT)
        currentView = v
        v?.setBackgroundColor(Color.RED)
    }

    override fun onTouch(v: View, event: MotionEvent): Boolean {
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                currentView?.setBackgroundColor(Color.TRANSPARENT)
                currentView = v
                v.setBackgroundColor(Color.RED)
                origX = v.x
                origY = v.y
                startX = event.rawX
                startY = event.rawY
            }
            MotionEvent.ACTION_MOVE -> if (currentView != null) {
                val view = currentView!!
                val x = ((event.rawX - startX) + origX).toInt()
                val y = ((event.rawY - startY) + origY).toInt()

                val el = view.tag as OscElement
                el.changePosition(x * VIRTUAL_SCREEN_WIDTH / layout.width, y * VIRTUAL_SCREEN_HEIGHT / layout.height)
                el.updateView()
            }
        }

        return true
    }

}

class ConfigureControls : Activity() {

    private var callback: ConfigureCallback? = null
    private var osc = Osc()

    public override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        setContentView(R.layout.configure_controls)

        val cb = ConfigureCallback(this)
        callback = cb

        val container: RelativeLayout = findViewById(R.id.controlsContainer)
        osc.placeConfigurableElements(container, cb)
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        if (hasFocus) {
            hideAndroidControls(this)
        }
    }

    private fun changeOpacity(delta: Float) {
        val view = callback?.currentView ?: return
        val el =  view.tag as OscElement
        el.changeOpacity(delta)
        el.updateView()
    }

    private fun changeSize(delta: Int) {
        val view = callback?.currentView ?: return
        val el =  view.tag as OscElement
        el.changeSize(delta)
        el.updateView()
    }

    fun clickOpacityPlus(v: View) {
        changeOpacity(0.1f)
    }

    fun clickOpacityMinus(v: View) {
        changeOpacity(-0.1f)
    }

    fun clickSizePlus(v: View) {
        changeSize(5)
    }

    fun clickSizeMinus(v: View) {
        changeSize(-5)
    }

    fun clickResetControls(v: View) {
        osc.resetElements(applicationContext)
    }

    fun clickBack(v: View) {
        finish()
    }

    /** Adds an own button that holds a keyboard key while touched. */
    fun clickAddKey(v: View) {
        val prefs = PreferenceManager.getDefaultSharedPreferences(this)
        showKeyDialog(CustomKeys.CustomKey(CustomKeys.newId(prefs), CustomKeys.KEYS[0].first, "", ""), isNew = true)
    }

    /** Changes or deletes the selected own button. */
    fun clickEditKey(v: View) {
        val button = callback?.currentView?.tag as? OscKeyButton
        if (button == null) {
            Toast.makeText(this, R.string.custom_key_select_first, Toast.LENGTH_SHORT).show()
            return
        }
        showKeyDialog(button.key, isNew = false)
    }

    private fun dp(value: Int) =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value.toFloat(), resources.displayMetrics).toInt()

    private fun showKeyDialog(key: CustomKeys.CustomKey, isNew: Boolean) {
        val prefs = PreferenceManager.getDefaultSharedPreferences(this)
        val container: RelativeLayout = findViewById(R.id.controlsContainer)

        val keySpinner = Spinner(this).apply {
            adapter = ArrayAdapter(this@ConfigureControls, android.R.layout.simple_spinner_dropdown_item,
                CustomKeys.KEYS.map { it.second })
            setSelection(CustomKeys.KEYS.indexOfFirst { it.first == key.keyCode }.coerceAtLeast(0))
        }
        val labelInput = EditText(this).apply {
            setSingleLine(true)
            filters = arrayOf(InputFilter.LengthFilter(8))
            setText(key.label)
            hint = getString(R.string.custom_key_label_hint)
        }

        // Icons: the first entry ("Aa") shows the label instead.
        var icon = key.icon
        val iconRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        val choices = ArrayList<Pair<String, View>>()
        fun mark() = choices.forEach { (name, view) ->
            view.setBackgroundColor(if (name == icon) 0x66c9a465 else Color.TRANSPARENT)
        }
        val labelChoice = TextView(this).apply {
            text = "Aa"
            textSize = 20f
            gravity = Gravity.CENTER
        }
        choices += "" to labelChoice
        CustomKeys.ICONS.forEach { (name, res) ->
            choices += name to ImageView(this).apply {
                setImageResource(res)
                scaleType = ImageView.ScaleType.FIT_CENTER
                setPadding(dp(4), dp(4), dp(4), dp(4))
            }
        }
        choices.forEach { (name, view) ->
            view.setOnClickListener { icon = name; mark() }
            iconRow.addView(view, LinearLayout.LayoutParams(dp(52), dp(52)).apply { marginEnd = dp(4) })
        }
        mark()

        val menusBox = CheckBox(this).apply {
            setText(R.string.custom_key_menus)
            isChecked = key.menus
            setPadding(paddingLeft, dp(10), paddingRight, dp(4))
        }

        fun caption(id: Int) = TextView(this).apply {
            setText(id)
            setPadding(0, dp(10), 0, dp(2))
        }
        val form = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(8), dp(20), 0)
            addView(caption(R.string.custom_key_key))
            addView(keySpinner)
            addView(caption(R.string.custom_key_label))
            addView(labelInput)
            addView(caption(R.string.custom_key_icon))
            addView(HorizontalScrollView(this@ConfigureControls).apply { addView(iconRow) })
            addView(menusBox)
        }

        val dialog = AlertDialog.Builder(this, R.style.LauncherDialog)
            .setTitle(if (isNew) R.string.btn_custom_key_add else R.string.btn_custom_key_edit)
            .setView(android.widget.ScrollView(this).apply { addView(form) })
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(android.R.string.ok) { _, _ ->
                val changed = key.copy(
                    keyCode = CustomKeys.KEYS[keySpinner.selectedItemPosition].first,
                    label = labelInput.text.toString().trim(),
                    icon = icon,
                    menus = menusBox.isChecked
                )
                val keys = CustomKeys.load(prefs).filterNot { it.id == key.id } + changed
                CustomKeys.save(prefs, keys)
                val button = osc.addKeyButton(container, callback!!, changed)
                callback?.select(button.view)
            }
        if (!isNew) {
            dialog.setNeutralButton(R.string.custom_key_delete) { _, _ ->
                CustomKeys.save(prefs, CustomKeys.load(prefs).filterNot { it.id == key.id })
                osc.removeKeyButton(container, key.id, forget = true)
                callback?.currentView = null
            }
        }
        dialog.show()
    }

}
