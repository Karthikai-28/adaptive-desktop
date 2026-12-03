# Methods called by the bundled panel's JavaScript must keep their names.
-keepclassmembers class * {
    @android.webkit.JavascriptInterface <methods>;
}
