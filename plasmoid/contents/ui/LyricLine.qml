import QtQuick
import org.kde.kirigami as Kirigami

Item {
    id: rootLine

    property string text: ""
    property bool isPlaying: true
    property int fontSize: 12
    property real rollY: 0
    property real lineOpacity: 0

    clip: true

    function rollIn(newText) {
        exitAnim.stop()
        text = newText
        enterAnim.restart()
    }

    function rollOut() {
        enterAnim.stop()
        exitAnim.restart()
    }

    Text {
        id: label
        anchors.left: parent.left
        anchors.right: parent.right
        y: Math.round((rootLine.height - height) / 2 + rootLine.rollY)
        text: rootLine.text
        opacity: rootLine.lineOpacity * (rootLine.isPlaying ? 0.96 : 0.68)
        color: Kirigami.Theme.textColor
        font.pixelSize: rootLine.fontSize
        font.weight: Font.Medium
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }

    ParallelAnimation {
        id: enterAnim
        NumberAnimation {
            target: rootLine
            property: "rollY"
            from: 16
            to: 0
            duration: 260
            easing.type: Easing.OutCubic
        }
        NumberAnimation {
            target: rootLine
            property: "lineOpacity"
            from: 0.0
            to: 1.0
            duration: 210
            easing.type: Easing.OutQuad
        }
    }

    ParallelAnimation {
        id: exitAnim
        NumberAnimation {
            target: rootLine
            property: "rollY"
            to: -16
            duration: 260
            easing.type: Easing.OutCubic
        }
        NumberAnimation {
            target: rootLine
            property: "lineOpacity"
            to: 0.0
            duration: 190
            easing.type: Easing.OutQuad
        }
    }
}
