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
    readonly property color warnBg:   "#3a3020"
    readonly property color warnText: "#f0a040"

    // ── State ─────────────────────────────────────────────────────────────────
    property bool reassigning: false
    property var  categoryNames: []   // populated from backend

    // ── File assignment model ─────────────────────────────────────────────────
    ListModel { id: assignModel }

    // ── Backend connections ───────────────────────────────────────────────────
    Connections {
        target: backend

        function onAssignmentDataReady(filesJson, categoryNamesJson) {
            root.categoryNames = JSON.parse(categoryNamesJson)
            assignModel.clear()
            var files = JSON.parse(filesJson)
            for (var i = 0; i < files.length; i++) {
                assignModel.append({
                    fileName:      files[i].name,
                    filePath:      files[i].path,
                    category:      files[i].category,
                    catIndex:      files[i].category_index,
                    confidence:    files[i].confidence,
                    needsReview:   files[i].needs_review
                })
            }
        }
        function onAssignCompleted() {
            root.reassigning = false
        }
        function onAssignError(message) {
            root.reassigning = false
            errorText.text = message
        }
    }

    Component.onCompleted: {
        backend.getAssignmentData()
    }

    // ── Column widths (logical) ───────────────────────────────────────────────
    readonly property int colFileName:   220
    readonly property int colCategory:   160
    readonly property int colConfidence: 100
    readonly property int colReview:      80

    // ── Main layout ───────────────────────────────────────────────────────────
    ColumnLayout {
        anchors { fill: parent; margins: 28 }
        spacing: 18

        Text {
            text: "第 3 步 — 分配确认"
            font { pixelSize: 22; bold: true }
            color: textPrim
        }
        Text {
            text: "检查每个文件的分配结果。黄色高亮行表示置信度较低，请手动确认。可通过下拉框更改分类。"
            font.pixelSize: 13; color: textSec
            wrapMode: Text.WordWrap; Layout.fillWidth: true
        }

        // ── Toolbar ───────────────────────────────────────────────────────────
        RowLayout {
            Layout.fillWidth: true; spacing: 10

            Button {
                text: root.reassigning ? "重新分配中…" : "🔄 重新分配"
                implicitHeight: 36; implicitWidth: 120
                enabled: !root.reassigning
                onClicked: {
                    root.reassigning = true
                    errorText.text = ""
                    backend.reassignFiles()
                }
                contentItem: Text {
                    text: parent.text; font.pixelSize: 13
                    color: parent.enabled ? root.textPrim : root.textSec
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
                background: Rectangle {
                    radius: 7; border.width: 1
                    border.color: parent.enabled ? root.divider : "transparent"
                    color: parent.hovered ? root.bgCard : root.bgPanel
                }
            }

            // Legend
            RowLayout {
                spacing: 6
                Rectangle { width: 14; height: 14; radius: 2; color: root.warnBg; border.color: root.warnText; border.width: 1 }
                Text { text: "低置信度 / 需要审核"; font.pixelSize: 12; color: textSec }
            }

            Item { Layout.fillWidth: true }

            Rectangle {
                width: summaryText.implicitWidth + 16; height: 28; radius: 8
                color: Qt.rgba(91/255, 140/255, 255/255, 0.15)
                Text {
                    id: summaryText
                    anchors.centerIn: parent
                    text: assignModel.count + " 个文件"
                    font.pixelSize: 12; color: root.accent
                }
            }
        }

        Text {
            id: errorText; text: ""; font.pixelSize: 12; color: "#ff6b6b"
            visible: text !== ""; wrapMode: Text.WordWrap; Layout.fillWidth: true
        }

        // ── Table ─────────────────────────────────────────────────────────────
        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true
            radius: 10; color: bgCard; border.color: divider; clip: true

            ColumnLayout {
                anchors.fill: parent; spacing: 0

                // Table header
                Rectangle {
                    Layout.fillWidth: true; height: 36
                    color: bgPanel
                    radius: 10
                    // Square off the bottom corners via overlay
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 10; color: bgPanel }

                    RowLayout {
                        anchors { fill: parent; leftMargin: 14; rightMargin: 14 }
                        spacing: 0
                        Text { text: "文件名";   font.pixelSize: 12; color: textSec; width: root.colFileName }
                        Text { text: "分类";     font.pixelSize: 12; color: textSec; width: root.colCategory }
                        Text { text: "置信度";   font.pixelSize: 12; color: textSec; width: root.colConfidence }
                        Text { text: "审核";     font.pixelSize: 12; color: textSec; width: root.colReview; horizontalAlignment: Text.AlignHCenter }
                        Item { Layout.fillWidth: true }
                    }
                }

                // Rows
                ListView {
                    id: assignList
                    Layout.fillWidth: true; Layout.fillHeight: true
                    model: assignModel; clip: true; spacing: 1

                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                    delegate: Rectangle {
                        id: assignRow
                        width: assignList.width
                        height: 42
                        // Highlight low confidence or needs_review rows
                        color: (model.needsReview || model.confidence < 0.6)
                               ? root.warnBg
                               : (index % 2 === 0 ? root.bgCard : "transparent")

                        RowLayout {
                            anchors { fill: parent; leftMargin: 14; rightMargin: 14 }
                            spacing: 0

                            // File name
                            Column {
                                width: root.colFileName; spacing: 1
                                Text {
                                    width: root.colFileName - 8
                                    text: model.fileName; font.pixelSize: 13; color: root.textPrim
                                    elide: Text.ElideMiddle
                                }
                                Text {
                                    width: root.colFileName - 8
                                    text: model.filePath; font.pixelSize: 10; color: root.textSec
                                    elide: Text.ElideLeft
                                }
                            }

                            // Category ComboBox
                            ComboBox {
                                id: catCombo
                                width: root.colCategory - 10
                                height: 30
                                model: root.categoryNames
                                currentIndex: assignModel.get(index).catIndex

                                contentItem: Text {
                                    leftPadding: 8
                                    text: catCombo.displayText
                                    font.pixelSize: 12
                                    color: root.textPrim
                                    verticalAlignment: Text.AlignVCenter
                                    elide: Text.ElideRight
                                }
                                background: Rectangle {
                                    radius: 6
                                    color: catCombo.hovered ? root.bgPanel : "transparent"
                                    border.color: catCombo.hovered ? root.accent : root.divider
                                }
                                delegate: ItemDelegate {
                                    width: catCombo.width
                                    contentItem: Text {
                                        leftPadding: 8
                                        text: modelData
                                        font.pixelSize: 12
                                        color: root.textPrim
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                    background: Rectangle {
                                        color: parent.hovered
                                               ? Qt.rgba(91/255,140/255,255/255,0.15)
                                               : root.bgCard
                                    }
                                }
                                popup: Popup {
                                    y: catCombo.height; width: catCombo.width
                                    padding: 4
                                    background: Rectangle { radius: 8; color: root.bgCard; border.color: root.divider }
                                    contentItem: ListView {
                                        implicitHeight: contentHeight
                                        model: catCombo.delegateModel
                                        clip: true
                                    }
                                }
                                onActivated: {
                                    backend.updateFileCategory(index, currentIndex)
                                    assignModel.setProperty(index, "catIndex", currentIndex)
                                    assignModel.setProperty(index, "category", catCombo.currentText)
                                }
                            }

                            // Confidence bar + percentage
                            Row {
                                width: root.colConfidence; spacing: 6; leftPadding: 4
                                Rectangle {
                                    width: 50; height: 8; radius: 4
                                    color: root.bgPanel
                                    anchors.verticalCenter: parent.verticalCenter
                                    Rectangle {
                                        width: parent.width * model.confidence
                                        height: parent.height; radius: 4
                                        color: model.confidence >= 0.8 ? "#4caf7d"
                                             : model.confidence >= 0.6 ? root.accent
                                             : root.warnText
                                    }
                                }
                                Text {
                                    text: Math.round(model.confidence * 100) + "%"
                                    font.pixelSize: 12
                                    color: model.confidence < 0.6 ? root.warnText : root.textSec
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                            }

                            // Needs review icon
                            Item {
                                width: root.colReview
                                Text {
                                    anchors.centerIn: parent
                                    text: model.needsReview ? "⚠" : ""
                                    font.pixelSize: 16
                                    color: root.warnText
                                }
                            }

                            Item { Layout.fillWidth: true }
                        }
                    }
                }
            }
        }

        // Bottom action
        RowLayout {
            Layout.fillWidth: true
            Item { Layout.fillWidth: true }
            Button {
                text: "下一步 →"; implicitHeight: 40; implicitWidth: 120
                enabled: assignModel.count > 0 && !root.reassigning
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
