// Copyright (C) 2026 Rüzgar Cengiz
// SPDX-License-Identifier: GPL-3.0-or-later

import QtQuick
import QtQuick.Window
import org.kde.layershell 1.0 as LayerShell

Window {
    width: 240
    height: 36
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
    title: "OKULIX Göz"

    LayerShell.Window.scope: "okulix-panel-goz"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityNone
    LayerShell.Window.exclusionZone: -1

    visible: true

    Rectangle {
        y: 6
        width: parent.width
        height: 30
        radius: 15
        color: "#99000000"

        Canvas {
            id: goz
            x: 8; y: 3; width: 34; height: 24
            onPaint: {
                var c = getContext("2d");
                c.reset();
                c.strokeStyle = "white"; c.lineWidth = 1.8;
                c.beginPath(); c.moveTo(6, 12);
                c.quadraticCurveTo(17, 2, 28, 12); c.quadraticCurveTo(17, 22, 6, 12);
                c.stroke();
                c.fillStyle = "white";
                c.beginPath(); c.arc(17, 12, 3.4, 0, 2 * Math.PI); c.fill();
            }
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            x: 42
            text: "Okul paneli kontrol ediyor"
            color: "white"
            font.pixelSize: 13
            font.bold: true
        }
    }
}
