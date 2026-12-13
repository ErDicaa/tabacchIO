plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val tabacchioUrl: String = (project.findProperty("TABACCHIO_URL") as String?)
    ?.trim()
    ?.takeIf { it.isNotEmpty() }
    ?: "https://tabacchio.onrender.com"

android {
    namespace = "it.tabacchio.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "it.tabacchio.app"
        minSdk = 24
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"

        buildConfigField("String", "TABACCHIO_URL", "\"$tabacchioUrl\"")
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
}
