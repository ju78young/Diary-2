# 기본 ProGuard/R8 설정 (release 빌드용)
-keepclassmembers class com.jangjinguk.diary.WebAppBridge {
    public *;
}
-keep class com.jangjinguk.diary.** { *; }
