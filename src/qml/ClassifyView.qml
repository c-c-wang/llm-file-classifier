import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Item {
    id: root
    signal stepCompleted()

    readonly property color bg:       "#1e1f26"
    readonly property color bgCard:   "#2d2e3b"
    readonly property color bgPanel:  "#252630"
    readonly property color accent:   "#5b8cff"
    readonly property color textPrim: "#e8e9f0"
    readonly property color textSec:  "#8a8da8"
    readonly property color divider:  "#373848"

    // ── State ─────────────────────────────────────────────────────────────────
    property int    selectedMode:   0      // 0=简单 1=LLM 2=自定义
    property bool   classifying:    false
    property bool   classifyDone:   false
    property real   classifyProgress: 0.0
    property string statusText:     ""

    // ── Category model ────────────────────────────────────────────────────────
    ListModel { id: categoryModel }

    // ── Backend connections ───────────────────────────────────────────────────
    Connections {
        target: backend

        function onClassifyProgressUpdated(progress, status) {
            root.classifyProgress = progress
            root.statusText = status
        }
        function onClassifyCompleted() {
            root.classifying    = false
            root.classifyDone   = true
            root.classifyProgress = 1.0
        }
        function onClassifyError(message) {
            root.classifying = false
            errorText.text = message
        }
        function onCategoriesUpdated(categoriesJson) {
            categoryModel.clear()
            var cats = JSON.parse(categoriesJson)
            for (var i = 0; i < cats.length; i++) {
                categoryModel.append({
                    catName:      cats[i].name,
                    catDesc:      cats[i].description,
                    catFileCount: cats[i].file_count
                })
            }
        }
    }

    // ── Add Category dialog ───────────────────────────────────────────────────
    Dialog {
        id: addCatDialog
        title: "添加新分类"
        modal: true
        anchors.centerIn: parent
        width: 380
        standardButtons: Dialog.Ok | Dialog.Cancel

        background: Rectangle {
            radius: 12
            color: root.bgCard
            border.color: root.divider
        }
        header: Rectangle {
            height: 50
            color: "transparent"
            Text {
                anchors { left: parent.left; leftMargin: 20; verticalCenter: parent.verticalCenter }
                text: addCatDialog.title
                font { pixelSize: 16; bold: true }
                color: root.textPrim
            }
        }

        ColumnLayout {
            width: parent.width
            spacing: 14

            Text { text: "分类名称"; font.pixelSize: 13; color: root.textSec }
            TextField {
                id: newCatName
                Layout.fillWidth: true
                placeholderText: "例：图片、文档、视频…"
                color: root.textPrim
                background: Rectangle {
                    radius: 7
                    color: root.bgPanel
                    border.color: parent.activeFocus ? root.accent : root.divider
                }
            }
            Text { text: "描述（可选）"; font.pixelSize: 13; color: root.textSec }
            TextField {
                id: newCatDesc
                Layout.fillWidth: true
                placeholderText: "分类说明"
                color: root.textPrim
                background: Rectangle {
                    radius: 7
                    color: root.bgPanel
                    border.color: parent.activeFocus ? root.accent : root.divider
                }
            }
        }

        onAccepted: {
            if (newCatName.text.trim() !== "") {
                backend.addCategory(newCatName.text.trim(), newCatDesc.text.trim())
                newCatName.text = ""
                newCatDesc.text = ""
            }
        }
    }

    // ── Main layout ───────────────────────────────────────────────────────────
    ColumnLayout {
        anchors { fill: parent; margins: 28 }
        spacing: 18

        Text {
            text: "第 2 步 — 分类设置"
            font { pixelSize: 22; bold: true }
            color: textPrim
        }
        Text {
            text: "选择分类模式并运行分类，随后可以调整分类列表。"
            font.pixelSize: 13; color: textSec
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        // ── Mode selector ─────────────────────────────────────────────────────
        Rectangle {
            Layout.fillWidth: true
            height: modeColumn.implicitHeight + 28
            radius: 10
            color: bgCard
            border.color: divider

            ColumnLayout {
                id: modeColumn
                anchors { fill: parent; margins: 14 }
                spacing: 10

                Text {
                    text: "分类模式"
                    font { pixelSize: 13; bold: true }
                    color: textPrim
                }

                RowLayout {
                    spacing: 24
                    Repeater {
                        model: ["简单模式", "LLM 模式", "自定义模式"]
                        delegate: RadioButton {
                            id: rb
                            text: modelData
                            checked: root.selectedMode === index
                            enabled: !root.classifying
                            onClicked: root.selectedMode = index

                            contentItem: Text {
                                leftPadding: rb.indicator.width + 8
                                text: rb.text
                                font.pixelSize: 13
                                color: root.textPrim
                                verticalAlignment: Text.AlignVCenter
                            }
                            indicator: Rectangle {
                                implicitWidth: 18; implicitHeight: 18
                                x: rb.leftPadding
                                y: (rb.height - height) / 2
                                radius: 9
                                border.color: rb.checked ? root.accent : root.textSec
                                border.width: 2
                                color: "transparent"
                                Rectangle {
                                    anchors.centerIn: parent
                                    width: 8; height: 8; radius: 4
                                    color: root.accent
                                    visible: rb.checked
                                }
                            }
                        }
                    }
                }

                // Custom prompt area
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    visible: root.selectedMode === 2

                    Text { text: "自定义提示词"; font.pixelSize: 12; color: textSec }
                    ScrollView {
                        Layout.fillWidth: true
                        height: 90
                        clip: true
                        TextArea {
                            id: customPrompt
                            placeholderText: "输入自定义分类提示词，描述您期望的分类方式…"
                            wrapMode: TextArea.Wrap
                            color: textPrim
                            font.pixelSize: 12
                            background: Rectangle {
                                radius: 7
                                color: root.bgPanel
                                border.color: parent.activeFocus ? root.accent : root.divider
                            }
                        }
                    }
                }
            }
        }

        // ── Classify button + progress ────────────────────────────────────────
        RowLayout {
            Layout.fillWidth: true
            spacing: 14

            Button {
                text: root.classifying ? "分类中…" : "开始分类"
                implicitHeight: 40; implicitWidth: 120
                enabled: !root.classifying
                onClicked: {
                    errorText.text = ""
                    root.classifying    = true
                    root.classifyDone   = false
                    root.classifyProgress = 0.0
                    categoryModel.clear()
                    backend.startClassify(root.selectedMode,
                        root.selectedMode === 2 ? customPrompt.text : "")
                }
                contentItem: Text {
                    text: parent.text; font.pixelSize: 14
                    color: parent.enabled ? "#fff" : root.textSec
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
                background: Rectangle {
                    radius: 8
                    color: parent.enabled
                           ? (parent.hovered ? Qt.lighter(root.accent, 1.15) : root.accent)
                           : root.bgPanel
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                visible: root.classifying || root.classifyDone

                ProgressBar {
                    id: classifyBar
                    Layout.fillWidth: true
                    from: 0; to: 1; value: root.classifyProgress
                    background: Rectangle { radius: 4; color: root.bgCard }
                    contentItem: Item {
                        Rectangle {
                            width: parent.width * classifyBar.visualPosition
                            height: parent.height; radius: 4; color: root.accent
                        }
                    }
                }
                Text {
                    text: root.statusText
                    font.pixelSize: 11; color: textSec
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }
        }

        Text {
            id: errorText
            text: ""; font.pixelSize: 12; color: "#ff6b6b"
            visible: text !== ""; wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        // ── Category list ─────────────────────────────────────────────────────
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 8
            visible: categoryModel.count > 0

            RowLayout {
                Layout.fillWidth: true
                    Text {
                        text: "分类列表"
                        font { pixelSize: 15; bold: true }
                        color: textPrim
                    }
                Rectangle {
                    width: badge.implicitWidth + 16; height: 22; radius: 11
                    color: Qt.rgba(91/255, 140/255, 255/255, 0.2)
                      Text {
                          id: badge
                          anchors.centerIn: parent
                          text: categoryModel.count + " 个分类"
                          font.pixelSize: 11
                          color: root.accent
                      }
                }
                Item { Layout.fillWidth: true }
                Button {
                    text: "+ 添加分类"; implicitHeight: 32; implicitWidth: 100
                    onClicked: addCatDialog.open()
                    contentItem: Text {
                        text: parent.text; font.pixelSize: 12
                        color: root.accent
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    background: Rectangle {
                        radius: 7
                        color: parent.hovered ? Qt.rgba(91/255,140/255,255/255,0.15) : "transparent"
                        border.color: root.accent; border.width: 1
                    }
                }
            }

            // Header row
            Rectangle {
                Layout.fillWidth: true; height: 30; radius: 6; color: bgPanel
                RowLayout {
                    anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
                    Text { text: "分类名称"; font.pixelSize: 12; color: textSec; Layout.preferredWidth: 140 }
                    Text { text: "描述";     font.pixelSize: 12; color: textSec; Layout.fillWidth: true }
                    Text { text: "文件数";   font.pixelSize: 12; color: textSec; width: 60; horizontalAlignment: Text.AlignRight }
                    Item  { width: 60 }
                }
            }

            ListView {
                id: catList
                Layout.fillWidth: true
                Layout.fillHeight: true
                model: categoryModel
                clip: true
                spacing: 2

                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                delegate: Rectangle {
                    id: catRow
                    width: catList.width
                    height: 40
                    radius: 7
                    color: catRowMouse.containsMouse ? Qt.rgba(91/255,140/255,255/255,0.08) : (index%2===0 ? bgCard : "transparent")

                    property bool editing: false

                    MouseArea { id: catRowMouse; anchors.fill: parent; hoverEnabled: true }

                    RowLayout {
                        anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
                        spacing: 0

                        // Name (inline-edit on double-click)
                        Loader {
                            Layout.preferredWidth: 140
                            sourceComponent: catRow.editing ? nameEditComp : nameLabelComp
                        }
                        Component {
                            id: nameLabelComp
                            Text {
                                text: model.catName; font.pixelSize: 13; color: root.textPrim
                                elide: Text.ElideRight
                                MouseArea {
                                    anchors.fill: parent
                                    onDoubleClicked: catRow.editing = true
                                }
                            }
                        }
                        Component {
                            id: nameEditComp
                            TextField {
                                text: model.catName
                                font.pixelSize: 13; color: root.textPrim
                                background: Rectangle { radius: 4; color: root.bgPanel; border.color: root.accent }
                                onEditingFinished: {
                                    if (text.trim() !== "") backend.renameCategory(index, text.trim())
                                    catRow.editing = false
                                }
                                Component.onCompleted: forceActiveFocus()
                            }
                        }

                        Text {
                            text: model.catDesc; font.pixelSize: 12; color: textSec
                            elide: Text.ElideRight; Layout.fillWidth: true
                        }
                        Text {
                            text: model.catFileCount; font.pixelSize: 12; color: textSec
                            width: 60; horizontalAlignment: Text.AlignRight
                        }
                        // Delete button
                        Item { width: 60
                            ToolButton {
                                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                                text: "✕"; font.pixelSize: 13
                                implicitWidth: 28; implicitHeight: 28
                                visible: catRowMouse.containsMouse
                                contentItem: Text {
                                    text: parent.text; font: parent.font
                                    color: parent.hovered ? "#ff6b6b" : root.textSec
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                }
                                background: Rectangle {
                                    radius: 5
                                    color: parent.hovered ? Qt.rgba(255,107,107,0.15) : "transparent"
                                }
                                onClicked: backend.deleteCategory(index)
                            }
                        }
                    }
                }
            }
        }

        // Placeholder
        Item {
            Layout.fillWidth: true; Layout.fillHeight: true
            visible: categoryModel.count === 0 && !root.classifying
            Column {
                anchors.centerIn: parent; spacing: 10
                Text { anchors.horizontalCenter: parent.horizontalCenter; text: "🏷️"; font.pixelSize: 42; color: textSec }
                Text { anchors.horizontalCenter: parent.horizontalCenter; text: "运行分类后，分类列表将显示在此处"; font.pixelSize: 13; color: textSec }
            }
        }

        // Bottom action
        RowLayout {
            Layout.fillWidth: true
            Item { Layout.fillWidth: true }
            Button {
                text: "下一步 →"; implicitHeight: 40; implicitWidth: 120
                enabled: root.classifyDone && categoryModel.count > 0
                onClicked: root.stepCompleted()
                contentItem: Text {
                    text: parent.text; font.pixelSize: 14
                    color: parent.enabled ? "#fff" : root.textSec
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                }
                background: Rectangle {
                    radius: 8
                    color: parent.enabled ? (parent.hovered ? Qt.lighter(root.accent,1.15) : root.accent) : root.bgPanel
                }
            }
        }
    }
}
