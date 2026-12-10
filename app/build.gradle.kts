plugins {
    id("com.android.application")
}

android {
    namespace = "dev.personal.vanguardorbit"
    compileSdk = 36

    defaultConfig {
        applicationId = "dev.personal.vanguardorbit"
        // Watch Face Format v2 needs Wear OS 5 (API 34) or newer. The Watch8 Classic runs Wear OS 6.
        minSdk = 34
        targetSdk = 36
        versionCode = 1
        versionName = "1.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            // personal sideload build: signed with the local debug key
            signingConfig = signingConfigs.getByName("debug")
        }
    }
}
