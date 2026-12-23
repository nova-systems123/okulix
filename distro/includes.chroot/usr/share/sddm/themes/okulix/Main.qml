/*
    OKULIX login screen (SDDM). Same screen as the lock screen (KilitArayuz.qml); logs teachers into their
    own account: phone scan (one-time token from the OKULIX Kilit service), "Telefonum yok" (6-digit PIN or
    app code), forgotten PIN (master password), or the admin.
    SPDX-License-Identifier: GPL-2.0-or-later
*/

import QtQuick
import QtQuick.VirtualKeyboard
import "file:///usr/share/okulix/qml"

Item {
    id: root
    width: 1280
    height: 800
    property string sonToken: ""
    property bool mesgul: false
    property var deneme: ({})
    function girisBaslat(hesap, sifre) {
        mesgul = true;
        mesgulBitti.restart();
        sddm.login(hesap, sifre, sessionModel.lastIndex);
    }
    Timer { id: mesgulBitti; interval: 12000; onTriggered: root.mesgul = false }

    KilitArayuz {
        id: ui
        anchors.fill: parent
        girisEkrani: true
        klavye: Qt.inputMethod.visible ? keyboard.height : 0
        onIstek: (kind, user, token) => {
            var hesap = (kind === "yonetici" || kind === "pin" || kind === "ana") ? (ui.durum.yonetici || "")
                      : kind === "ogretmen" ? ui.linuxAdi(user) : "";
            if (hesap === "") { ui.basarisiz(""); return; }
            root.girisBaslat(hesap, token);
        }
    }
    Connections {
        target: sddm
        function onLoginFailed() {
            root.mesgul = false;
            mesgulBitti.stop();
            root.sonToken = "";
            ui.basarisiz("");
        }
    }

    Timer {
        interval: 700; running: true; repeat: true
        onTriggered: {
            var x = new XMLHttpRequest();
            x.onreadystatechange = function() {
                if (x.readyState !== XMLHttpRequest.DONE || x.responseText.length === 0) return;
                try {
                    var d = JSON.parse(x.responseText);
                    if (!d.t || d.t === root.sonToken || root.mesgul) return;
                    var n = root.deneme[d.t] || 0;
                    if (n >= 2) return;
                    root.deneme[d.t] = n + 1;
                    root.sonToken = d.t;
                    ui.busy = true;
                    root.girisBaslat(d.u, "okx1\u001f!tok\u001f" + d.t);
                } catch (e) {}
            };
            x.open("GET", "file:///run/okulix-kilit/giris.json");
            x.send();
        }
    }

    Row {
        anchors.left: parent.left; anchors.leftMargin: 22 * ui.u
        anchors.bottom: parent.bottom; anchors.bottomMargin: 14 * ui.u
        spacing: 22 * ui.u
        Repeater {
            model: [{ t: ui.en ? "⟳  Restart" : "⟳  Yeniden başlat", f: "reboot", ok: sddm.canReboot }, { t: ui.en ? "⏻  Shut down" : "⏻  Kapat", f: "off", ok: sddm.canPowerOff }]
            Text {
                required property var modelData
                visible: modelData.ok
                text: modelData.t; color: "white"; opacity: 0.75
                font.family: "Noto Sans"; font.pixelSize: 17 * ui.u
                MouseArea { anchors.fill: parent; anchors.margins: -10
                            onClicked: parent.modelData.f === "reboot" ? sddm.reboot() : sddm.powerOff() }
            }
        }
    }

    InputPanel {
        id: keyboard
        z: 99
        anchors.left: parent.left; anchors.right: parent.right
        y: Qt.inputMethod.visible ? parent.height - height : parent.height
        Behavior on y { NumberAnimation { duration: 180 } }
    }
}
