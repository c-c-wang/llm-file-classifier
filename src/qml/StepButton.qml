import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Rectangle {
    id: root

    property int stepNumber: 1
    property string stepName: ""
    property string status: "not_started"  // not_started | in_progress | completed
    property bool active: false

    signal clicked()

    height: 44
    radius: 8
    color: {
        if (!enabled) return "transparent"
        if (active) return Qt.rgba(91/255, 140/255, 255/255, 0.15)
        if (mouseArea.containsMouse) return Qt.rgba(255, 255, 255, 0.04)
        return "transparent"
    }

    Behavior on color { ColorAnimation { duration: 120 } }

    MouseArea {
        id: mouseArea
        anchors.fill: parent
        hoverEnabled: root.enabled
        cursorShape: root.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: if (root.enabled) root.clicked()
    }

    RowLayout {
        anchors { fill: parent; leftMargin: 10; rightMargin: 10 }
        spacing: 10

        // Status indicator
        Rectangle {
            width: 26; height: 26
            radius: 13
            color: {
                if (root.status === "completed") return "#4caf84"
                if (root.status === "in_progress") return "#5b8cff"
                return "#373848"
            }
            border.width: root.status === "not_started" ? 1.5 : 0
            border.color: "#4e506a"

            Text {
                anchors.centerIn: parent
                text: {
                    if (root.status === "completed") return "✓"
                    return root.stepNumber.toString()
                }
                font { pixelSize: root.status === "completed" ? 14 : 12; bold: true }
                color: {
                    if (root.status === "not_started") return "#8a8da8"
                    return "#ffffff"
                }
            }
        }

        // Step name
        Text {
            Layout.fillWidth: true
            text: root.stepName
            font.pixelSize: 14
            color: {
                if (!root.enabled) return "#555770"
                if (root.active) return "#e8e9f0"
                return "#8a8da8"
            }
            elide: Text.ElideRight
        }
    }
}
