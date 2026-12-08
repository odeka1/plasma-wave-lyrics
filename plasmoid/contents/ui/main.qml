import QtQuick
import QtQuick.Layouts
import QtWebSockets
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid

PlasmoidItem {
    id: root

    readonly property int barCount: 24
    readonly property int barWidth: Math.max(1, Plasmoid.configuration.barWidth)
    readonly property int barSpacing: Math.max(1, Plasmoid.configuration.barSpacing)
    readonly property int waveGroupWidth: barCount * barWidth + (barCount - 1) * barSpacing
    readonly property bool showLyrics: Plasmoid.configuration.showLyrics
    readonly property bool transparentBg: Plasmoid.configuration.transparentBg
    readonly property int horizPad: 10
    readonly property int fixedPillWidth: showLyrics
        ? Math.max(waveGroupWidth + horizPad * 2 + 40, Plasmoid.configuration.pillWidth)
        : (waveGroupWidth + horizPad * 2)
    readonly property color accentColor: parseBarColor(Plasmoid.configuration.barColor)

    function parseBarColor(val) {
        if (typeof val === "string" && /^#([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/.test(val.trim())) {
            return Qt.color(val.trim())
        }
        return Qt.color("#a4c3ff")
    }

    property var bars: [
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    ]
    property string lyricText: ""
    property string trackTitle: ""
    property string trackArtist: ""
    property string albumName: ""
    property string artUrl: ""
    property string playerName: ""
    property string playerStatus: "Stopped"
    property bool isPlaying: false
    property real durationSec: 0
    property real positionSec: 0
    property bool shuffle: false
    property string loopMode: "None"
    property bool canSeek: false
    property bool canNext: true
    property bool canPrev: true

    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    switchWidth: 460
    switchHeight: 180
    preferredRepresentation: Plasmoid.formFactor === PlasmaCore.Types.Planar ? fullRepresentation : null

    toolTipMainText: trackTitle.length > 0 ? trackTitle : i18n("Wave Lyrics")
    toolTipSubText: {
        var parts = []
        if (trackArtist.length > 0) parts.push(trackArtist)
        if (lyricText.length > 0) parts.push("♪ " + lyricText)
        parts.push(i18n("Click to open media controls"))
        return parts.join("\n")
    }

    Plasmoid.contextualActions: [
        PlasmaCore.Action {
            text: isPlaying ? i18n("Pause") : i18n("Play")
            icon.name: isPlaying ? "media-playback-pause" : "media-playback-start"
            onTriggered: root.sendCmd("play_pause")
        },
        PlasmaCore.Action {
            text: i18n("Previous Track")
            icon.name: "media-skip-backward"
            onTriggered: root.sendCmd("prev")
        },
        PlasmaCore.Action {
            text: i18n("Next Track")
            icon.name: "media-skip-forward"
            onTriggered: root.sendCmd("next")
        }
    ]

    function sendCmd(cmd, value) {
        if (ws.status === WebSocket.Open) {
            var payload = { cmd: cmd }
            if (value !== undefined) {
                payload.value = value
            }
            ws.sendTextMessage(JSON.stringify(payload))
        }
    }

    WebSocket {
        id: ws
        url: "ws://127.0.0.1:" + Plasmoid.configuration.wsPort
        active: true

        onTextMessageReceived: function(message) {
            try {
                var data = JSON.parse(message)
                if (Array.isArray(data.bars) && data.bars.length === root.barCount) {
                    root.bars = data.bars
                }
                var nextLyric = typeof data.lyric === "string" ? data.lyric : ""
                if (nextLyric !== root.lyricText) {
                    root.lyricText = nextLyric
                }
                root.trackTitle = typeof data.title === "string" ? data.title : ""
                root.trackArtist = typeof data.artist === "string" ? data.artist : ""
                root.albumName = typeof data.album === "string" ? data.album : ""
                root.artUrl = typeof data.artUrl === "string" ? data.artUrl : ""
                root.playerName = typeof data.player === "string" ? data.player : ""
                root.playerStatus = typeof data.status === "string" ? data.status : "Stopped"
                root.isPlaying = Boolean(data.playing)
                root.durationSec = typeof data.duration === "number" ? data.duration : 0
                root.positionSec = typeof data.position === "number" ? data.position : 0
                root.shuffle = Boolean(data.shuffle)
                root.loopMode = typeof data.loop === "string" ? data.loop : "None"
                root.canSeek = Boolean(data.canSeek)
                root.canNext = data.canNext !== undefined ? Boolean(data.canNext) : true
                root.canPrev = data.canPrev !== undefined ? Boolean(data.canPrev) : true
            } catch (e) {
            }
        }

        onStatusChanged: function(status) {
            if (status === WebSocket.Error || status === WebSocket.Closed) {
                root.lyricText = ""
                root.isPlaying = false
                root.bars = [
                    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
                ]
                reconnectTimer.restart()
            }
        }
    }

    Timer {
        id: reconnectTimer
        interval: 2000
        repeat: false
        onTriggered: {
            ws.active = false
            ws.active = true
        }
    }

    compactRepresentation: Item {
        id: container

        property bool useSlotA: true

        Layout.minimumWidth: root.fixedPillWidth
        Layout.preferredWidth: root.fixedPillWidth
        Layout.maximumWidth: root.fixedPillWidth
        Layout.fillHeight: true
        implicitWidth: root.fixedPillWidth
        implicitHeight: 28

        Component.onCompleted: {
            if (root.lyricText.length > 0) {
                slotA.rollIn(root.lyricText)
                useSlotA = false
            }
        }

        Rectangle {
            id: pill
            anchors.fill: parent
            radius: 7
            color: {
                if (!root.transparentBg) {
                    return Qt.rgba(10 / 255, 31 / 255, 48 / 255, 0.88)
                }
                return (pillHover.hovered || root.expanded)
                    ? Qt.rgba(236 / 255, 239 / 255, 244 / 255, 0.08)
                    : "transparent"
            }
            border.width: root.transparentBg ? 0 : 1
            border.color: {
                if (root.transparentBg) {
                    return "transparent"
                }
                return (pillHover.hovered || root.expanded)
                    ? Qt.rgba(root.accentColor.r, root.accentColor.g, root.accentColor.b, 0.40)
                    : Qt.rgba(8 / 255, 20 / 255, 32 / 255, 0.92)
            }
            clip: true

            Behavior on color {
                ColorAnimation { duration: 150 }
            }

            Row {
                anchors.fill: parent
                anchors.leftMargin: root.horizPad
                anchors.rightMargin: root.horizPad
                spacing: 0

                Item {
                    id: lyricSlot
                    height: parent.height
                    visible: root.showLyrics
                    width: root.showLyrics
                        ? Math.max(0, root.fixedPillWidth - root.horizPad * 2 - root.waveGroupWidth)
                        : 0
                    clip: true

                    LyricLine {
                        id: slotA
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.rightMargin: 10
                        height: parent.height
                        fontSize: Plasmoid.configuration.lyricFontSize
                        isPlaying: root.isPlaying
                    }

                    LyricLine {
                        id: slotB
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.rightMargin: 10
                        height: parent.height
                        fontSize: Plasmoid.configuration.lyricFontSize
                        isPlaying: root.isPlaying
                    }

                    Connections {
                        target: root
                        function onLyricTextChanged() {
                            if (root.lyricText.length > 0) {
                                if (container.useSlotA) {
                                    slotB.rollOut()
                                    slotA.rollIn(root.lyricText)
                                } else {
                                    slotA.rollOut()
                                    slotB.rollIn(root.lyricText)
                                }
                                container.useSlotA = !container.useSlotA
                            } else {
                                slotA.rollOut()
                                slotB.rollOut()
                            }
                        }
                    }
                }

                Item {
                    id: waveSlot
                    width: root.waveGroupWidth
                    height: parent.height

                    Row {
                        id: barsRow
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.bottom: parent.bottom
                        anchors.bottomMargin: 4
                        height: Math.max(14, parent.height - 9)
                        spacing: root.barSpacing

                        Repeater {
                            model: root.barCount

                            Item {
                                required property int index
                                width: root.barWidth
                                height: barsRow.height

                                readonly property real val: (index < root.bars.length) ? root.bars[index] : 0

                                Rectangle {
                                    anchors.bottom: parent.bottom
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    height: Math.max(2, Math.round(val * parent.height))
                                    radius: 1
                                    color: Qt.rgba(
                                        root.accentColor.r,
                                        root.accentColor.g,
                                        root.accentColor.b,
                                        root.isPlaying ? 0.96 : (val > 0.03 ? 0.85 : 0.42)
                                    )
                                }
                            }
                        }
                    }
                }
            }

            HoverHandler {
                id: pillHover
                cursorShape: Qt.PointingHandCursor
            }

            TapHandler {
                acceptedButtons: Qt.LeftButton
                onTapped: root.expanded = !root.expanded
            }

            TapHandler {
                acceptedButtons: Qt.MiddleButton
                onTapped: root.sendCmd("play_pause")
            }
        }
    }

    fullRepresentation: MediaPopup {
        widgetRoot: root
    }
}
