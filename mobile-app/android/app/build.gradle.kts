plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "io.github.mmue90.betterbabycam.prototype"
    compileSdk = 35
    buildFeatures { buildConfig = true }
    val buildRevision = System.getenv("GITHUB_SHA")?.takeIf { it.matches(Regex("[0-9a-f]{40}")) } ?: "local"

    defaultConfig {
        applicationId = "io.github.mmue90.betterbabycam.prototype"
        minSdk = 29
        testInstrumentationRunner = "io.github.mmue90.betterbabycam.prototype.IdentityUpdateInstrumentation"
        targetSdk = 35
        versionCode = providers.gradleProperty("prototypeVersionCode").get().toInt()
        versionName = providers.gradleProperty("prototypeVersion").get()
        buildConfigField("String", "LAB_BUILD_REVISION", "\"$buildRevision\"")
    }

    // Signierschlüssel ausschließlich aus der lokalen Umgebung bzw. CI-Secrets laden.
    val signingPath = System.getenv("ANDROID_KEYSTORE_PATH")
    if (!signingPath.isNullOrBlank()) {
        signingConfigs.create("releaseKey") {
            storeFile = file(signingPath)
            storeType = "PKCS12"
            storePassword = requireNotNull(System.getenv("ANDROID_KEYSTORE_PASSWORD"))
            keyAlias = requireNotNull(System.getenv("ANDROID_KEY_ALIAS"))
            keyPassword = requireNotNull(System.getenv("ANDROID_KEY_PASSWORD"))
        }
        buildTypes.getByName("release") {
            signingConfig = signingConfigs.getByName("releaseKey")
        }
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
        release {
            isMinifyEnabled = false
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    implementation("org.java-websocket:Java-WebSocket:1.6.0")
    runtimeOnly("org.slf4j:slf4j-nop:2.0.16")
    implementation("com.google.code.gson:gson:2.13.2")
    // Gepinnter nativer WebRTC-Labor-Empfänger; kein Cloud-SDK.
    implementation("io.github.webrtc-sdk:android:150.7871.09")
    testImplementation("junit:junit:4.13.2")
}
