package com.tripledger.app

import android.app.Application
import androidx.hilt.work.HiltWorkerFactory
import androidx.work.Configuration
import coil.ImageLoader
import coil.ImageLoaderFactory
import coil.disk.DiskCache
import coil.util.DebugLogger
import com.tripledger.app.data.local.SessionStore
import dagger.hilt.android.HiltAndroidApp
import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import javax.inject.Inject

@HiltAndroidApp
class TripLedgerApp : Application(), Configuration.Provider, ImageLoaderFactory {

    @Inject lateinit var workerFactory: HiltWorkerFactory
    @Inject lateinit var sessionStore: SessionStore
    @Inject lateinit var okHttpClient: OkHttpClient

    override val workManagerConfiguration: Configuration
        get() = Configuration.Builder()
            .setWorkerFactory(workerFactory)
            .build()

    override fun onCreate() {
        super.onCreate()
        // Populate cached token & base URL before the first OkHttp request executes.
        runBlocking { sessionStore.warmUp() }
    }

    override fun newImageLoader(): ImageLoader =
        ImageLoader.Builder(this)
            // Use the authenticated OkHttpClient so private /trips/{id}/memories/{id}/content requests carry Bearer JWT.
            .okHttpClient(okHttpClient)
            .apply { if (BuildConfig.DEBUG) logger(DebugLogger()) }
            .diskCache {
                DiskCache.Builder()
                    .directory(cacheDir.resolve("tripledger_media_coil"))
                    .maxSizeBytes(64L * 1024L * 1024L)
                    .build()
            }
            .crossfade(true)
            .build()
}
