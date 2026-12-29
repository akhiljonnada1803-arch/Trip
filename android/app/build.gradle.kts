import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.google.dagger.hilt.android")
    id("com.google.devtools.ksp")
}

// Load external release signing credentials (never committed to Git).
val keystorePropertiesFile = rootProject.file("keystore.properties")
val keystoreProperties = Properties().apply {
    if (keystorePropertiesFile.isFile) {
        keystorePropertiesFile.inputStream().use { load(it) }
    }
}
fun signingValue(propKey: String, envKey: String): String? =
    (keystoreProperties.getProperty(propKey) ?: System.getenv(envKey))?.takeIf { it.isNotBlank() }

val releaseStoreFile = signingValue("storeFile", "TRIPLEDGER_KEYSTORE_PATH")
val releaseStorePassword = signingValue("storePassword", "TRIPLEDGER_KEYSTORE_PASSWORD")
val releaseKeyAlias = signingValue("keyAlias", "TRIPLEDGER_KEY_ALIAS")
val releaseKeyPassword = signingValue("keyPassword", "TRIPLEDGER_KEY_PASSWORD")
val hasReleaseSigning = !releaseStoreFile.isNullOrBlank() &&
    !releaseStorePassword.isNullOrBlank() &&
    !releaseKeyAlias.isNullOrBlank() &&
    !releaseKeyPassword.isNullOrBlank()

// Deployed Vercel HTTPS domain; overridable with -PPROD_API_URL / TRIPLEDGER_PROD_API_URL.
val prodApiUrlRaw = (project.findProperty("PROD_API_URL") as String?
    ?: System.getenv("TRIPLEDGER_PROD_API_URL")
    ?: "https://tripledger-api.vercel.app/").trim()
val prodApiUrl = if (prodApiUrlRaw.endsWith("/")) prodApiUrlRaw else "$prodApiUrlRaw/"

// Debug defaults to production HTTPS so physical phones work immediately.
// Override locally with -PDEBUG_API_URL=http://10.0.2.2:8000/ or TRIPLEDGER_DEBUG_API_URL.
val debugApiUrlRaw = (project.findProperty("DEBUG_API_URL") as String?
    ?: System.getenv("TRIPLEDGER_DEBUG_API_URL")
    ?: prodApiUrl).trim()
val debugApiUrl = if (debugApiUrlRaw.endsWith("/")) debugApiUrlRaw else "$debugApiUrlRaw/"

android {
    namespace = "com.tripledger.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.tripledger.app"
        minSdk = 26
        targetSdk = 34
        versionCode = 1
        versionName = "1.0.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        vectorDrawables {
            useSupportLibrary = true
        }
    }

    signingConfigs {
        if (hasReleaseSigning) {
            create("release") {
                storeFile = file(releaseStoreFile!!)
                storePassword = releaseStorePassword
                keyAlias = releaseKeyAlias
                keyPassword = releaseKeyPassword
            }
        }
    }

    buildTypes {
        debug {
            // Defaults to https://tripledger-api.vercel.app/; override via -PDEBUG_API_URL for local dev.
            buildConfigField("String", "DEFAULT_BASE_URL", "\"$debugApiUrl\"")
        }
        release {
            isMinifyEnabled = false
            buildConfigField("String", "DEFAULT_BASE_URL", "\"$prodApiUrl\"")
            if (hasReleaseSigning) {
                signingConfig = signingConfigs.getByName("release")
            }
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    composeOptions {
        kotlinCompilerExtensionVersion = "1.5.10"
    }
    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.06.00")
    implementation(composeBom)
    androidTestImplementation(composeBom)

    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.core:core-splashscreen:1.0.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.3")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.3")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.3")
    implementation("androidx.activity:activity-compose:1.9.0")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.navigation:navigation-compose:2.7.7")

    // Hilt DI
    implementation("com.google.dagger:hilt-android:2.51.1")
    ksp("com.google.dagger:hilt-compiler:2.51.1")
    implementation("androidx.hilt:hilt-navigation-compose:1.2.0")
    implementation("androidx.hilt:hilt-work:1.2.0")
    ksp("androidx.hilt:hilt-compiler:1.2.0")

    // Room
    implementation("androidx.room:room-runtime:2.6.1")
    implementation("androidx.room:room-ktx:2.6.1")
    ksp("androidx.room:room-compiler:2.6.1")

    // WorkManager & DataStore
    implementation("androidx.work:work-runtime-ktx:2.9.0")
    implementation("androidx.datastore:datastore-preferences:1.1.1")

    // Networking
    implementation("com.squareup.retrofit2:retrofit:2.11.0")
    implementation("com.squareup.retrofit2:converter-gson:2.11.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.squareup.okhttp3:logging-interceptor:4.12.0")

    // Coroutines
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")

    // Image loading & disk caching for signed cloud URLs
    implementation("io.coil-kt:coil-compose:2.6.0")

    // Tests
    testImplementation("junit:junit:4.13.2")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
