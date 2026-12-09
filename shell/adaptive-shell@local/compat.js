// What differs between the GNOME Shell versions Adaptive runs on.
//
// The source is written for GNOME 42 (Ubuntu 22.04) and built for 45 and
// later by scripts/build-shell-esm.py (Ubuntu 24.04: 46, 26.04: 50). The
// build changes how modules load; this file is where an API GNOME changed is
// answered, once, for every caller. On 42 each helper does exactly what the
// code did before it existed.
//
// Which version changed what, so it can be checked against GNOME's porting
// guides: 43 replaced the system menu with Quick Settings; 46 removed
// add_actor/remove_actor (St.ScrollView takes its child with set_child),
// renamed Shell.BlurEffect's sigma to radius (twice the value), and made
// MessageTray sources and notifications take one object of properties; 49
// dropped Meta.Window.get_maximized() and the flags of maximize/unmaximize.

/* exported shellMajor, systemMenu, systemMenuName, setScrollChild, blurProps,
   maximizeFlags, isMaximized, maximize, unmaximize, MAXIMIZED_BOTH,
   notificationSource, showNotification */

const { Clutter, Cogl, Meta, St } = imports.gi;
const Config = imports.misc.config;
const Main = imports.ui.main;
const MessageTray = imports.ui.messageTray;
const Calendar = imports.ui.calendar;
const MessageList = imports.ui.messageList;

var shellMajor = parseInt(`${Config.PACKAGE_VERSION}`.split('.')[0], 10) || 42;

// ------------------------------------------------------------ system menu

// GNOME 42's system menu (Wi-Fi, sound, power) is the aggregate menu; 43 and
// later replaced it with Quick Settings. Both are a PanelMenu.Button with a
// popup `menu` (whose `box` holds GNOME's sections) and an `_indicators` box
// in the top bar, which is all Adaptive's Control Center uses.
function systemMenuName() {
    return Main.panel.statusArea.aggregateMenu ? 'aggregateMenu' : 'quickSettings';
}

function systemMenu() {
    return Main.panel.statusArea.aggregateMenu || Main.panel.statusArea.quickSettings || null;
}

// --------------------------------------------------------------- actors

function setScrollChild(scroll, child) {
    if (shellMajor >= 46)
        scroll.set_child(child);
    else
        scroll.add_actor(child);
}

// Shell.BlurEffect's strength: `sigma` until 45, `radius` (twice it) from 46.
function blurProps(sigma) {
    return shellMajor >= 46 ? { radius: sigma * 2 } : { sigma };
}

// ------------------------------------------------------------- windows

var MAXIMIZED_BOTH = 3;    // Meta.MaximizeFlags.HORIZONTAL | VERTICAL

// The flags a window is maximized in: 0, 1 (horizontally), 2 (vertically)
// or 3 (both), as get_maximized() gave them before GNOME 49.
function maximizeFlags(window) {
    if (typeof window.get_maximized === 'function')
        return window.get_maximized();
    if (typeof window.get_maximize_flags === 'function')
        return window.get_maximize_flags();
    return window.is_maximized() ? MAXIMIZED_BOTH : 0;
}

function isMaximized(window) {
    return maximizeFlags(window) !== 0;
}

function maximize(window) {
    if (shellMajor >= 49)
        window.maximize();
    else
        window.maximize(Meta.MaximizeFlags.BOTH);
}

function unmaximize(window) {
    if (shellMajor >= 49)
        window.unmaximize();
    else
        window.unmaximize(Meta.MaximizeFlags.BOTH);
}

// ------------------------------------------------------------ bluetooth

// GNOME 43 on, the Bluetooth indicator keeps GNOME's own BtClient wrapper as
// _client, with the GnomeBluetooth.Client inside it and the airplane-mode
// (rfkill) proxy beside that; on 42 both are the indicator's own.
function bluetoothClient(indicator) {
    const client = indicator && indicator._client;
    if (!client)
        return null;
    if (typeof client.get_devices === 'function')
        return client;
    const inner = client._client;
    return inner && typeof inner.get_devices === 'function' ? inner : null;
}

function bluetoothRfkill(indicator) {
    if (!indicator)
        return null;
    return indicator._proxy || (indicator._client && indicator._client._proxy) || null;
}

// -------------------------------------------------------- notifications

// A notification as the shade shows it. Up to GNOME 45 the message takes a
// separate time label; from 46 it shows the notification's time itself
// (TimeLabel is gone, and the class moved to messageList).
function notificationMessage(notification) {
    const Message = Calendar.NotificationMessage || MessageList.NotificationMessage;
    const message = new Message(notification);
    notificationMessageTime(message, notification);
    return message;
}

// After the notification changed: its time again, where the message has a label for it.
function notificationMessageTime(message, notification) {
    if (Calendar.TimeLabel && message.setSecondaryActor)
        message.setSecondaryActor(new Calendar.TimeLabel(notification.datetime));
}

// A tray source's icon changed: a signal of its own before GNOME 46, the
// icon property's notify after.
var SOURCE_ICON_CHANGED = shellMajor >= 46 ? 'notify::icon' : 'icon-updated';

// A notification changed (title, body, time, urgency): its own 'updated'
// signal before GNOME 46; 46 made those properties and dropped the signal.
var NOTIFICATION_UPDATED = shellMajor >= 46 ? 'notify' : 'updated';

// A scroll view's vertical adjustment: through its scroll bar before GNOME 46,
// a property of the view after (GNOME 48 removed the scroll bar getters).
function scrollAdjustment(view) {
    return view.vadjustment || view.vscroll.adjustment;
}

// Did a modal grab (Main.pushModal) take the whole seat? GNOME 48 dropped
// Clutter.Grab's seat state; a grab there always holds keyboard and pointer.
function grabHoldsSeat(grab) {
    if (typeof grab.get_seat_state !== 'function')
        return true;
    return grab.get_seat_state() === Clutter.GrabState.ALL;
}

// The actor an event happened on: the stage answers from GNOME 44, and on 50
// the event's own source no longer names it.
function eventActor(event) {
    return global.stage.get_event_actor
        ? global.stage.get_event_actor(event) : event.get_source();
}

// Chrome (Main.layoutManager.addChrome) parameters: GNOME 49 has no X11
// session and no input region to keep, and 50 refuses affectsInputRegion.
function chromeParams(params) {
    if (shellMajor < 49)
        return params;
    const { affectsInputRegion: _unused, ...rest } = params;
    return rest;
}

// A picture for an actor's content from a GdkPixbuf: a Clutter.Image before
// GNOME 48 (50 has none), an St.ImageContent made with the stage's Cogl
// context after.
function imageFromPixbuf(pixbuf) {
    const format = pixbuf.get_has_alpha() ? Cogl.PixelFormat.RGBA_8888 : Cogl.PixelFormat.RGB_888;
    const pixels = [pixbuf.read_pixel_bytes(), format,
        pixbuf.get_width(), pixbuf.get_height(), pixbuf.get_rowstride()];
    if (Clutter.Image) {
        const image = new Clutter.Image();
        image.set_bytes(...pixels);
        return image;
    }
    const image = St.ImageContent.new_with_preferred_size(pixbuf.get_width(), pixbuf.get_height());
    image.set_bytes(global.stage.context.get_backend().get_cogl_context(), ...pixels);
    return image;
}

// A message tray source of our own, added to the tray. `onDestroy` runs when
// GNOME destroys it (the last notification gone), as it did before.
function notificationSource(title, iconName, onDestroy) {
    const source = shellMajor >= 46
        ? new MessageTray.Source({ title, iconName })
        : new MessageTray.Source(title, iconName);
    if (onDestroy)
        source.connect('destroy', onDestroy);
    Main.messageTray.add(source);
    return source;
}

function showNotification(source, title, body, { transient = false } = {}) {
    if (shellMajor >= 46) {
        const notification = new MessageTray.Notification({ source, title, body, isTransient: transient });
        source.addNotification(notification);
        return notification;
    }
    const notification = new MessageTray.Notification(source, title, body);
    notification.setTransient(transient);
    source.showNotification(notification);
    return notification;
}
