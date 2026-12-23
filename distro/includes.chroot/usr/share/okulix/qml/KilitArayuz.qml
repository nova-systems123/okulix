// Copyright (C) 2026 Rüzgar Cengiz
// SPDX-License-Identifier: GPL-3.0-or-later

/*
    OKULIX Kilit — the screen shared by the login screen (SDDM, Main.qml) and the lock screen
    (KDE screen locker, LockScreen.qml). Layout: clock left, card right (QR / "Telefonum yok" form /
    forgotten password / admin), plus the "close X's session?" question.

    The host wires `istek(kind, user, token)` to its login backend and calls `basarisiz()` / `bitti()`.
    kind: "pin" | "ana" | "yonetici" | "gec" | "iptal"   ("pin" and "ana" name no account: the service finds the
    teacher from the PIN / master password; on the login screen it then logs them in with a one-time token)
    Status (durum.json) and the QR image come from the OKULIX Kilit service in /run/okulix-kilit.
    SPDX-License-Identifier: GPL-2.0-or-later
*/
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property bool girisEkrani: false
    signal istek(string kind, string user, string token)
    signal zamanAsimi()

    property var durum: ({})
    readonly property bool buzlu: durum.duzen === "buzlu"
    readonly property real kenar: (buzlu ? 130 : 70) * u
    property int qrV: 0
    property string mod: "qr"
    property string pin: ""
    property bool busy: false
    property string hata: ""
    property string sonIstek: ""
    property date now: new Date()
    readonly property real u: Math.max(0.7, Math.min(width / 1280, height / 800))
    property real klavye: 0
    readonly property bool kurulum: girisEkrani && durum.kurulum === true
    readonly property var gecis: durum.gecis || null
    readonly property bool en: durum.dil !== undefined ? durum.dil === "en" : Qt.locale().name.indexOf("en") === 0
    readonly property var enMetin: ({"Telefonum yok": "I have no phone", "Ana şifreyi tam yazın (ör. K7QM-4XPA-…).": "Type the whole master password (e.g. K7QM-4XPA-…).", "Ana şifre yanlış.": "Wrong master password.", "Yönetici şifresi yanlış.": "Wrong administrator password.", "PIN yanlış. Tekrar deneyin.": "Wrong PIN. Try again.", "Bekleyin…": "Please wait…", "Yanıt gelmedi. Lütfen tekrar deneyin.": "No answer. Please try again.", "Kurulum gerekli": "Setup needed", "Bu tahta henüz ayarlanmadı. Okul bilgilerini ayarlamak için yönetici olarak giriş yapın.": "This board isn't set up yet. Sign in as administrator to enter the school details.", "Yönetici girişi": "Administrator sign-in", "QR kod hazırlanıyor…": "Preparing the QR code…", "Telefonun kamerasıyla okutun": "Scan with your phone's camera", "Telefonum yok · PIN ile gir": "I have no phone · sign in with PIN", "Öğretmen girişi": "Teacher sign-in", "Kilidi aç": "Unlock", "PIN'inizi veya uygulamadaki 6 haneli kodu girin": "Enter your PIN or the 6-digit code from the app", "Açılıyor…": "Opening…", "PIN'imi unuttum": "I forgot my PIN", "Hesabınız açılırken verilen ana şifreyi yazın. Tahta sizi tanır, oturumunuzu açar ve yeni PIN'inizi gösterir.": "Type the master password you got when your account was created. The board recognises you, opens your session and shows your new PIN.", "Ana şifre (ör. K7QM-4XPA-…)": "Master password (e.g. K7QM-4XPA-…)", "Yönetici şifresi": "Administrator password", "Yeni PIN al": "Get a new PIN", "Giriş yap": "Sign in", "‹ Geri": "‹ Back", "Yönetici": "Administrator", "Yönetici oturumu hâlâ açık.": "The administrator session is still open.", " adlı öğretmenin oturumu hâlâ açık.": "'s session is still open.", "Kapatıp ": "Close it and open it for ", " için açmak ister misiniz? Açık programlar kapanacak; ": "? Open programs will close; ", "Akıllı Tahta'daki ders otomatik kaydedilir.": "the lesson in Smart Board is saved automatically.", "Evet, kapat ve aç": "Yes, close and open", "Vazgeç": "Cancel", "⏱  Sayaç": "⏱  Timer", "Kronometre": "Stopwatch", "Sınav süresi": "Exam time", "Süre doldu": "Time's up", "Duraklat": "Pause", "Başlat": "Start", "Sıfırla": "Reset", "Kapat": "Close", "OKULIX Kilit hizmeti yanıt vermiyor — yönetici girişi çalışır.": "The OKULIX Lock service isn't responding — administrator sign-in still works.", "Tahta kimliği: ": "Board ID: "})
    function t(s) { return (en && enMetin[s] !== undefined) ? enMetin[s] : s; }
    readonly property var gunler: en ? ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
                                     : ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"]
    readonly property var aylar: en ? ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
                                    : ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
                                       "Eylül", "Ekim", "Kasım", "Aralık"]
    readonly property string sep: "\u001f"

    function linuxAdi(user) { return "o-" + user.replace(/[._]/g, "-"); }

    function poll() {
        var x = new XMLHttpRequest();
        x.onreadystatechange = function() {
            if (x.readyState !== XMLHttpRequest.DONE) return;
            if (x.status === 200 || (x.status === 0 && x.responseText.length > 0)) {
                try {
                    var d = JSON.parse(x.responseText);
                    root.durum = d;
                    if (d.qr_v !== root.qrV) root.qrV = d.qr_v;
                } catch (e) {}
            } else {
                root.durum = ({});
            }
        };
        x.open("GET", "file:///run/okulix-kilit/durum.json");
        x.send();
    }

    function gonder(kind, user, token) {
        if (busy) return;
        hata = "";
        busy = true;
        sonIstek = kind;
        root.istek(kind, user, token);
    }

    function tus(d) {
        if (busy || failTimer.running || durum.bekle || pin.length >= 6) return;
        hata = "";
        pin += d;
        if (pin.length === 6) gonderPin.restart();
    }
    function sil() { if (!busy) pin = pin.slice(0, -1); }
    Timer { id: gonderPin; interval: 160; onTriggered: root.gonder("pin", "", "okx1" + root.sep + "!pin" + root.sep + root.pin) }
    function submitAna() {
        var m = anaKod.text.replace(/[\s_-]/g, "");
        if (m.length < 8) { hata = root.t("Ana şifreyi tam yazın (ör. K7QM-4XPA-…)."); anaKod.forceActiveFocus(); return; }
        gonder("ana", "", "okx1" + sep + "!ana" + sep + anaKod.text);
    }
    function submitAdmin() {
        if (adminField.text.length === 0) { adminField.forceActiveFocus(); return; }
        gonder("yonetici", "", "okx1" + sep + "!yon" + sep + adminField.text);
    }

    function basarisiz(mesaj) {
        busy = false;
        if (sonIstek === "gec" || sonIstek === "iptal") { sonIstek = ""; return; }
        failTimer.mesaj = mesaj || "";
        poll();
        failTimer.restart();            // another teacher's session? the question comes from the service
    }
    function temizle() {
        pin = ""; adminField.text = ""; anaKod.text = "";
    }

    Timer {
        id: failTimer; interval: 900; property string mesaj: ""
        onTriggered: {
            if (root.gecis) { root.mod = "qr"; root.temizle(); return; }
            if (root.durum.aciliyor && mesaj === "") { root.busy = true; root.pin = ""; return; }
            root.hata = mesaj !== "" ? mesaj : (root.mod === "ana" ? root.t("Ana şifre yanlış.")
                                              : root.mod === "yonetici" ? root.t("Yönetici şifresi yanlış.")
                                              : root.t("PIN yanlış. Tekrar deneyin."));
            root.pin = ""; adminField.text = ""; anaKod.text = "";
            shake.start();
        }
    }
    Timer { interval: 15000; running: root.busy
            onTriggered: { root.zamanAsimi(); root.basarisiz(root.t("Yanıt gelmedi. Lütfen tekrar deneyin.")); } }
    Timer { interval: 2000; running: true; repeat: true; triggeredOnStart: true; onTriggered: root.poll() }
    Timer { interval: 1000; running: true; repeat: true; onTriggered: root.now = new Date() }
    Timer { interval: 90000; running: root.mod !== "qr" && !root.busy
            onTriggered: { root.mod = "qr"; root.temizle(); root.hata = ""; } }

    Image { anchors.fill: parent; source: "file:///usr/share/okulix/wallpaper.jpg"; fillMode: Image.PreserveAspectCrop; asynchronous: true }
    Rectangle { anchors.fill: parent; color: "#06140f"; opacity: 0.72 }
    MouseArea { anchors.fill: parent; onPressed: mouse => mouse.accepted = true }

    Rectangle {
        visible: root.buzlu
        x: parent.width * 0.05; y: parent.height * 0.07
        width: parent.width * 0.90; height: parent.height * 0.76
        radius: 40 * root.u
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#2effffff" }
            GradientStop { position: 1.0; color: "#14ffffff" }
        }
        border.color: "#4dffffff"; border.width: 1
    }

    ColumnLayout {
        anchors.left: parent.left; anchors.leftMargin: root.kenar
        anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: root.buzlu ? -parent.height * 0.05 : 0
        width: parent.width * 0.5
        spacing: 8 * root.u
        Image {
            source: "file:///usr/share/okulix/logo-green.png"
            sourceSize.width: 70 * root.u; sourceSize.height: 70 * root.u
            Layout.preferredWidth: 70 * root.u; Layout.preferredHeight: 70 * root.u
            fillMode: Image.PreserveAspectFit
        }
        Text { text: Qt.formatTime(root.now, "HH:mm"); color: "white"; Layout.topMargin: 6 * root.u
               font.family: "Noto Sans"; font.pixelSize: 132 * root.u; font.weight: Font.ExtraBold }
        Text { text: root.now.getDate() + " " + root.aylar[root.now.getMonth()] + " " + root.gunler[root.now.getDay()]
               color: "white"; opacity: 0.88; font.family: "Noto Sans"; font.pixelSize: 26 * root.u }
        Rectangle {
            visible: (root.durum.ders || "") !== "" && !(root.buzlu && root.durum.zil)
            Layout.topMargin: 14 * root.u
            radius: height / 2; color: "#26ffffff"; border.color: "#4dffffff"; border.width: 1
            implicitWidth: lessonText.implicitWidth + 36 * root.u; implicitHeight: lessonText.implicitHeight + 14 * root.u
            Text { id: lessonText; anchors.centerIn: parent; text: "☕  " + (root.durum.ders || ""); color: "white"
                   font.family: "Noto Sans"; font.pixelSize: 21 * root.u; font.weight: Font.Bold }
        }
        Text {
            visible: text !== ""
            text: [root.durum.okul || "", root.durum.sinif || ""].filter(function (s) { return s !== ""; }).join(" · ")
            color: "white"; opacity: 0.75; Layout.topMargin: 10 * root.u
            font.family: "Noto Sans"; font.pixelSize: 19 * root.u
        }
    }

    component Etiket: Text { color: "white"; opacity: 0.85; font.family: "Noto Sans"; font.pixelSize: 16 * root.u
                             Layout.fillWidth: true; wrapMode: Text.WordWrap }
    component Alan: TextField {
        Layout.fillWidth: true; Layout.preferredHeight: 54 * root.u
        font.family: "Noto Sans"; font.pixelSize: 20 * root.u
        readOnly: root.busy; color: "#222"; leftPadding: 14 * root.u
        background: Rectangle { radius: 12 * root.u; color: "white" }
        inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
    }
    component Dugme: Button {
        id: b
        property bool ana: false
        Layout.fillWidth: true; Layout.preferredHeight: 52 * root.u
        font.family: "Noto Sans"; font.pixelSize: 18 * root.u; font.weight: Font.Bold
        background: Rectangle { radius: 14 * root.u
            color: b.ana ? (b.enabled ? (b.down ? "#0b5e42" : "#0f7a55") : "#4d0f7a55") : (b.down ? "#40ffffff" : "#24ffffff")
            border.color: b.ana ? "transparent" : "#55ffffff"; border.width: 1 }
        contentItem: Text { text: b.text; font: b.font; color: "white"; wrapMode: Text.WordWrap
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
    }
    component Baglanti: Text {
        signal tik()
        color: "white"; opacity: 0.7; font.family: "Noto Sans"; font.pixelSize: 15 * root.u; font.underline: true
        MouseArea { anchors.fill: parent; anchors.margins: -8; onClicked: parent.tik() }
    }

    Rectangle {
        id: card
        property real shakeX: 0
        visible: !root.gecis
        width: 390 * root.u
        height: col.implicitHeight + 56 * root.u
        x: parent.width - width - root.kenar + shakeX
        y: root.klavye > 0 ? Math.max(12 * root.u, parent.height - root.klavye - height - 16 * root.u)
                           : root.buzlu ? parent.height * 0.45 - height / 2 : (parent.height - height) / 2
        Behavior on y { NumberAnimation { duration: 180 } }
        radius: 28 * root.u; color: root.buzlu ? "#12ffffff" : "#1affffff"
        border.color: root.buzlu ? "#26ffffff" : "#40ffffff"; border.width: 1
        SequentialAnimation {
            id: shake
            NumberAnimation { target: card; property: "shakeX"; to: -18; duration: 60 }
            NumberAnimation { target: card; property: "shakeX"; to: 18; duration: 90 }
            NumberAnimation { target: card; property: "shakeX"; to: -10; duration: 80 }
            NumberAnimation { target: card; property: "shakeX"; to: 0; duration: 70 }
        }

        ColumnLayout {
            id: col
            anchors.top: parent.top; anchors.topMargin: 28 * root.u
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width - 56 * root.u
            spacing: 13 * root.u

            Text { visible: root.kurulum && root.mod === "qr"; text: root.t("Kurulum gerekli"); color: "white"
                   font.family: "Noto Sans"; font.pixelSize: 26 * root.u; font.weight: Font.ExtraBold }
            Etiket { visible: root.kurulum && root.mod === "qr"
                     text: root.t("Bu tahta henüz ayarlanmadı. Okul bilgilerini ayarlamak için yönetici olarak giriş yapın.") }
            Dugme { visible: root.kurulum && root.mod === "qr"; ana: true; text: root.t("Yönetici girişi")
                    onClicked: { root.mod = "yonetici"; root.hata = ""; adminField.forceActiveFocus(); } }

            Rectangle {
                visible: root.mod === "qr" && !root.kurulum
                Layout.alignment: Qt.AlignHCenter
                Layout.preferredWidth: 250 * root.u; Layout.preferredHeight: 250 * root.u
                radius: 18 * root.u; color: "white"
                Image { id: qr; anchors.fill: parent; anchors.margins: 10 * root.u; cache: false; smooth: false
                        source: root.qrV > 0 ? "file:///run/okulix-kilit/qr.png?v=" + root.qrV : ""
                        fillMode: Image.PreserveAspectFit }
                Text { anchors.centerIn: parent; width: parent.width - 30 * root.u; visible: qr.status !== Image.Ready
                       horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; text: root.t("QR kod hazırlanıyor…")
                       color: "#555"; font.family: "Noto Sans"; font.pixelSize: 17 * root.u }
            }
            Text { visible: root.mod === "qr" && !root.kurulum; Layout.fillWidth: true
                   horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                   text: root.t("Telefonun kamerasıyla okutun"); color: "white"
                   font.family: "Noto Sans"; font.pixelSize: 19 * root.u; font.weight: Font.Bold }
            Dugme { visible: root.mod === "qr" && !root.kurulum; text: root.t("Telefonum yok · PIN ile gir")
                    onClicked: { root.mod = "form"; root.hata = ""; root.pin = ""; pinPad.forceActiveFocus(); } }

            Text { visible: root.mod === "form"; text: root.girisEkrani ? root.t("Öğretmen girişi") : root.t("Kilidi aç"); color: "white"
                   font.family: "Noto Sans"; font.pixelSize: 24 * root.u; font.weight: Font.ExtraBold }
            Etiket { visible: root.mod === "form"; text: root.t("PIN'inizi veya uygulamadaki 6 haneli kodu girin") }
            Row {
                id: noktalar
                visible: root.mod === "form"
                Layout.alignment: Qt.AlignHCenter; Layout.topMargin: 4 * root.u; Layout.bottomMargin: 6 * root.u
                spacing: 16 * root.u
                Repeater {
                    model: 6
                    Rectangle {
                        required property int index
                        width: 20 * root.u; height: width; radius: width / 2
                        color: index < root.pin.length ? "white" : "transparent"
                        border.color: "#b3ffffff"; border.width: 2
                        Behavior on color { ColorAnimation { duration: 90 } }
                    }
                }
            }
            GridLayout {
                id: pinPad
                visible: root.mod === "form"
                focus: root.mod === "form"
                Layout.fillWidth: true
                columns: 3; rowSpacing: 10 * root.u; columnSpacing: 10 * root.u; uniformCellWidths: true
                Keys.onPressed: event => {
                    if (event.text >= "0" && event.text <= "9" && event.text.length === 1) { root.tus(event.text); event.accepted = true; }
                    else if (event.key === Qt.Key_Backspace) { root.sil(); event.accepted = true; }
                    else if (event.key === Qt.Key_Escape) { root.mod = "qr"; root.temizle(); event.accepted = true; }
                }
                Repeater {
                    model: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "‹", "0", "⌫"]
                    Button {
                        id: k
                        required property string modelData
                        readonly property bool rakam: modelData !== "‹" && modelData !== "⌫"
                        Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.preferredHeight: 66 * root.u
                        focusPolicy: Qt.NoFocus
                        text: modelData
                        font.family: "Noto Sans"; font.pixelSize: (rakam ? 30 : 26) * root.u; font.weight: Font.Bold
                        background: Rectangle { radius: 18 * root.u
                            color: k.down ? "#55ffffff" : (k.rakam ? "#2effffff" : "transparent") }
                        contentItem: Text { text: k.text; font: k.font; color: "white"; opacity: k.rakam ? 1 : 0.8
                                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: modelData === "⌫" ? root.sil()
                                 : modelData === "‹" ? (root.mod = "qr", root.temizle(), root.hata = "")
                                 : root.tus(modelData)
                    }
                }
            }
            Etiket { visible: root.mod === "form" && (root.busy || failTimer.running || root.durum.bekle === true)
                     horizontalAlignment: Text.AlignHCenter; opacity: 0.8
                     text: root.durum.aciliyor ? root.t("Açılıyor…") : root.t("Bekleyin…") }

            Text { visible: root.mod === "ana"; text: root.t("PIN'imi unuttum"); color: "white"
                   font.family: "Noto Sans"; font.pixelSize: 24 * root.u; font.weight: Font.ExtraBold }
            Etiket { visible: root.mod === "ana"; opacity: 0.7
                     text: root.t("Hesabınız açılırken verilen ana şifreyi yazın. Tahta sizi tanır, oturumunuzu açar ve yeni PIN'inizi gösterir.") }
            Alan { id: anaKod; visible: root.mod === "ana"; placeholderText: root.t("Ana şifre (ör. K7QM-4XPA-…)")
                   inputMethodHints: Qt.ImhUppercaseOnly | Qt.ImhNoPredictiveText
                   onAccepted: root.submitAna() }

            Text { visible: root.mod === "yonetici"; text: root.t("Yönetici girişi"); color: "white"
                   font.family: "Noto Sans"; font.pixelSize: 24 * root.u; font.weight: Font.ExtraBold }
            Etiket { visible: root.mod === "yonetici"; text: root.t("Yönetici şifresi") }
            Alan { id: adminField; visible: root.mod === "yonetici"; echoMode: TextInput.Password
                   inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                   onAccepted: root.submitAdmin() }

            Text { visible: root.mod !== "qr" && root.hata !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap
                   text: root.hata; color: "#ffb4a8"; font.family: "Noto Sans"; font.pixelSize: 17 * root.u; font.weight: Font.Bold }
            RowLayout {
                visible: root.mod === "ana" || root.mod === "yonetici"
                Layout.fillWidth: true; spacing: 10 * root.u
                Dugme {
                    ana: true
                    text: root.busy || failTimer.running || root.durum.bekle ? root.t("Bekleyin…")
                          : root.mod === "ana" ? root.t("Yeni PIN al") : (root.girisEkrani ? root.t("Giriş yap") : root.t("Kilidi aç"))
                    enabled: !root.busy && !failTimer.running && !root.durum.bekle
                    onClicked: root.mod === "ana" ? root.submitAna() : root.submitAdmin()
                }
                Dugme { Layout.fillWidth: false; Layout.preferredWidth: 90 * root.u; text: root.t("‹ Geri")
                        onClicked: { root.mod = "qr"; root.temizle(); root.hata = ""; } }
            }
            RowLayout {
                visible: root.mod === "form"
                Layout.fillWidth: true
                Baglanti { text: root.t("PIN'imi unuttum"); onTik: { root.mod = "ana"; root.hata = ""; root.pin = ""; anaKod.forceActiveFocus(); } }
                Item { Layout.fillWidth: true }
                Baglanti { text: root.t("Yönetici"); onTik: { root.mod = "yonetici"; root.hata = ""; adminField.forceActiveFocus(); } }
            }
        }
    }

    Rectangle {
        visible: root.gecis !== null
        width: 520 * root.u
        height: gcol.implicitHeight + 60 * root.u
        x: parent.width - width - 60 * root.u
        anchors.verticalCenter: parent.verticalCenter
        radius: 28 * root.u; color: "#f2ffffff"
        ColumnLayout {
            id: gcol
            anchors.centerIn: parent
            width: parent.width - 60 * root.u
            spacing: 16 * root.u
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: "#10241c"
                   text: root.gecis ? (root.gecis.sahip === root.t("Yönetici") ? root.t("Yönetici oturumu hâlâ açık.")
                                                                      : root.gecis.sahip + root.t(" adlı öğretmenin oturumu hâlâ açık.")) : ""
                   font.family: "Noto Sans"; font.pixelSize: 25 * root.u; font.weight: Font.ExtraBold }
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: "#3a4a43"
                   text: root.gecis ? (root.t("Kapatıp ") + root.gecis.ad + root.t(" için açmak ister misiniz? Açık programlar kapanacak; ")
                                       + root.t("Akıllı Tahta'daki ders otomatik kaydedilir.")) : ""
                   font.family: "Noto Sans"; font.pixelSize: 18 * root.u }
            RowLayout {
                Layout.fillWidth: true; spacing: 12 * root.u
                Dugme { ana: true; text: root.t("Evet, kapat ve aç")
                        onClicked: root.gonder("gec", "", "okx1" + root.sep + "!gec" + root.sep + root.gecis.id) }
                Button {
                    id: vaz
                    Layout.fillWidth: true; Layout.preferredHeight: 52 * root.u; text: root.t("Vazgeç")
                    font.family: "Noto Sans"; font.pixelSize: 18 * root.u; font.weight: Font.Bold
                    background: Rectangle { radius: 14 * root.u; color: vaz.down ? "#dfe6e2" : "#f4f7f5"; border.color: "#c9d3ce" }
                    contentItem: Text { text: vaz.text; font: vaz.font; color: "#10241c"
                                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    onClicked: root.gonder("iptal", "", "okx1" + root.sep + "!iptal" + root.sep + root.gecis.id)
                }
            }
        }
    }

    Item {
        visible: root.buzlu && !!root.durum.zil && root.klavye === 0
        x: parent.width * 0.05; width: parent.width * 0.90
        y: parent.height * 0.86; height: 50 * root.u
        Text { anchors.left: parent.left; anchors.top: parent.top
               text: "🔔  " + (root.durum.zil ? root.durum.zil.sol : ""); color: "white"; opacity: 0.9
               font.family: "Noto Sans"; font.pixelSize: 19 * root.u; font.weight: Font.Bold }
        Text { anchors.right: parent.right; anchors.top: parent.top
               text: root.durum.zil ? root.durum.zil.sag : ""; color: "white"
               font.family: "Noto Sans"; font.pixelSize: 19 * root.u; font.weight: Font.Bold }
        Rectangle {
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
            height: 10 * root.u; radius: height / 2; color: "#26ffffff"
            Rectangle {
                height: parent.height; radius: parent.radius; color: "#f2a65a"
                width: parent.width * (root.durum.zil ? root.durum.zil.oran : 0)
                Behavior on width { NumberAnimation { duration: 600 } }
            }
        }
    }

    Rectangle {
        id: sayacBtn
        visible: !sayac.visible && !root.kurulum
        anchors.top: parent.top; anchors.topMargin: (root.buzlu ? 8 : 22) * root.u
        anchors.right: parent.right; anchors.rightMargin: 22 * root.u
        width: sayacT.implicitWidth + 36 * root.u; height: (root.buzlu ? 40 : 44) * root.u; radius: height / 2
        color: sayacMa.pressed ? "#40ffffff" : "#1fffffff"; border.color: "#40ffffff"; border.width: 1
        Text { id: sayacT; anchors.centerIn: parent; text: root.t("⏱  Sayaç"); color: "white"
               font.family: "Noto Sans"; font.pixelSize: 17 * root.u; font.weight: Font.Bold }
        MouseArea { id: sayacMa; anchors.fill: parent; onClicked: sayac.visible = true }
    }
    Rectangle {
        id: sayac
        visible: false
        anchors.fill: parent; color: "#06140f"; z: 50
        property bool sinav: false
        property bool calisiyor: false
        property real gecen: 0
        property real hedef: 40 * 60000
        property real kalan: hedef
        property real son: 0
        function iki(n) { return (n < 10 ? "0" : "") + n }
        function bicim(ms) {
            var t = Math.max(0, Math.round(ms / 1000)), h = Math.floor(t / 3600), m = Math.floor(t % 3600 / 60), s = t % 60;
            return (h > 0 ? h + ":" + iki(m) : iki(m)) + ":" + iki(s);
        }
        function sifirla() { calisiyor = false; gecen = 0; kalan = hedef }
        MouseArea { anchors.fill: parent; onPressed: mouse => mouse.accepted = true }
        Timer {
            interval: 200; repeat: true; running: sayac.calisiyor
            onTriggered: {
                var n = Date.now(), d = n - sayac.son; sayac.son = n;
                if (sayac.sinav) { sayac.kalan -= d; if (sayac.kalan <= 0) { sayac.kalan = 0; sayac.calisiyor = false } }
                else sayac.gecen += d;
            }
        }
        Row {
            anchors.top: parent.top; anchors.topMargin: 40 * root.u; anchors.horizontalCenter: parent.horizontalCenter
            spacing: 10 * root.u
            Repeater {
                model: [{ t: root.t("Kronometre"), s: false }, { t: root.t("Sınav süresi"), s: true }]
                Rectangle {
                    required property var modelData
                    width: 220 * root.u; height: 54 * root.u; radius: height / 2
                    color: sayac.sinav === modelData.s ? "#0f7a55" : "#1fffffff"
                    Text { anchors.centerIn: parent; text: parent.modelData.t; color: "white"
                           font.family: "Noto Sans"; font.pixelSize: 19 * root.u; font.weight: Font.Bold }
                    MouseArea { anchors.fill: parent; onClicked: { sayac.sinav = parent.modelData.s; sayac.sifirla() } }
                }
            }
        }
        Text {
            id: buyuk
            anchors.centerIn: parent; anchors.verticalCenterOffset: -30 * root.u
            text: sayac.bicim(sayac.sinav ? sayac.kalan : sayac.gecen)
            color: sayac.sinav && sayac.kalan <= 60000 && sayac.kalan > 0 ? "#f2a65a"
                   : (sayac.sinav && sayac.kalan === 0 ? "#ef6f6c" : "white")
            font.family: "Noto Sans"; font.pixelSize: 210 * root.u; font.weight: Font.Black
        }
        Text {
            anchors.top: buyuk.bottom; anchors.horizontalCenter: parent.horizontalCenter
            visible: sayac.sinav && sayac.kalan === 0
            text: root.t("Süre doldu"); color: "#ef6f6c"; font.family: "Noto Sans"; font.pixelSize: 40 * root.u; font.weight: Font.Bold
        }
        Row {
            visible: sayac.sinav && !sayac.calisiyor && sayac.kalan === sayac.hedef
            anchors.top: buyuk.bottom; anchors.topMargin: 10 * root.u; anchors.horizontalCenter: parent.horizontalCenter
            spacing: 10 * root.u
            Repeater {
                model: [10, 20, 30, 40, 60, 80]
                Rectangle {
                    required property int modelData
                    width: 92 * root.u; height: 50 * root.u; radius: 14 * root.u
                    color: sayac.hedef === modelData * 60000 ? "#0f7a55" : "#1fffffff"
                    Text { anchors.centerIn: parent; text: parent.modelData + " dk"; color: "white"
                           font.family: "Noto Sans"; font.pixelSize: 18 * root.u; font.weight: Font.Bold }
                    MouseArea { anchors.fill: parent; onClicked: { sayac.hedef = parent.modelData * 60000; sayac.kalan = sayac.hedef } }
                }
            }
        }
        Row {
            anchors.bottom: parent.bottom; anchors.bottomMargin: 60 * root.u; anchors.horizontalCenter: parent.horizontalCenter
            spacing: 16 * root.u
            Repeater {
                model: ["bas", "sifir", "kapat"]
                Rectangle {
                    required property string modelData
                    width: 210 * root.u; height: 68 * root.u; radius: 20 * root.u
                    color: modelData === "bas" ? "#0f7a55" : "#26ffffff"
                    Text {
                        anchors.centerIn: parent; color: "white"; font.family: "Noto Sans"; font.pixelSize: 21 * root.u; font.weight: Font.Bold
                        text: parent.modelData === "bas" ? (sayac.calisiyor ? root.t("Duraklat") : root.t("Başlat"))
                              : (parent.modelData === "sifir" ? root.t("Sıfırla") : root.t("Kapat"))
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            if (parent.modelData === "bas") {
                                if (!sayac.calisiyor && sayac.sinav && sayac.kalan === 0) return;
                                sayac.son = Date.now(); sayac.calisiyor = !sayac.calisiyor;
                            } else if (parent.modelData === "sifir") sayac.sifirla();
                            else sayac.visible = false;
                        }
                    }
                }
            }
        }
    }
    Rectangle {
        visible: !sayac.visible && sayac.calisiyor
        anchors.top: sayacBtn.bottom; anchors.topMargin: 8 * root.u; anchors.right: sayacBtn.right
        width: rozetT.implicitWidth + 30 * root.u; height: 36 * root.u; radius: height / 2; color: "#e60f7a55"
        Text { id: rozetT; anchors.centerIn: parent; color: "white"; font.family: "Noto Sans Mono"; font.pixelSize: 17 * root.u; font.weight: Font.Bold
               text: sayac.bicim(sayac.sinav ? sayac.kalan : sayac.gecen) }
        MouseArea { anchors.fill: parent; onClicked: sayac.visible = true }
    }

    Rectangle {
        visible: (root.durum.mesaj || "") !== ""
        anchors.top: parent.top; anchors.topMargin: 30 * root.u
        anchors.horizontalCenter: parent.horizontalCenter
        radius: height / 2; color: "#e60f7a55"
        width: msgText.implicitWidth + 50 * root.u; height: msgText.implicitHeight + 22 * root.u
        Text { id: msgText; anchors.centerIn: parent; text: root.durum.mesaj || ""; color: "white"
               font.family: "Noto Sans"; font.pixelSize: 19 * root.u; font.weight: Font.Bold }
    }
    Text {
        anchors.bottom: parent.bottom; anchors.bottomMargin: 16 * root.u
        anchors.horizontalCenter: parent.horizontalCenter
        text: root.durum.mod === undefined ? root.t("OKULIX Kilit hizmeti yanıt vermiyor — yönetici girişi çalışır.")
                                           : ""
        color: "white"; opacity: 0.7; font.family: "Noto Sans"; font.pixelSize: 15 * root.u
    }
    Text {
        visible: (root.durum.tahta || "") !== ""
        anchors.bottom: parent.bottom; anchors.bottomMargin: 16 * root.u
        anchors.right: parent.right; anchors.rightMargin: 22 * root.u
        text: root.t("Tahta kimliği: ") + (root.durum.tahta || "")
        color: "white"; opacity: 0.45; font.family: "Noto Sans Mono"; font.pixelSize: 13 * root.u
    }
}
