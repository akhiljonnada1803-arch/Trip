package com.tripledger.app.di

import android.content.Context
import androidx.room.Room
import androidx.work.WorkManager
import com.google.gson.Gson
import com.tripledger.app.BuildConfig
import com.tripledger.app.data.local.SessionStore
import com.tripledger.app.data.local.TripLedgerDatabase
import com.tripledger.app.data.remote.SessionExpiryHandler
import com.tripledger.app.data.remote.TripLedgerApi
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import java.util.concurrent.TimeUnit
import javax.inject.Named
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object AppModule {

    @Provides
    @Singleton
    fun provideGson(): Gson = Gson()

    @Provides
    @Singleton
    fun provideDatabase(@ApplicationContext context: Context): TripLedgerDatabase =
        Room.databaseBuilder(context, TripLedgerDatabase::class.java, "tripledger.db")
            .addMigrations(
                TripLedgerDatabase.MIGRATION_1_2,
                TripLedgerDatabase.MIGRATION_2_3,
                TripLedgerDatabase.MIGRATION_3_4,
                TripLedgerDatabase.MIGRATION_4_5,
                TripLedgerDatabase.MIGRATION_5_6,
                TripLedgerDatabase.MIGRATION_6_7,
                TripLedgerDatabase.MIGRATION_7_8,
                TripLedgerDatabase.MIGRATION_8_9
            )
            .build()

    @Provides
    @Singleton
    fun provideOkHttpClient(
        sessionStore: SessionStore,
        sessionExpiryHandler: SessionExpiryHandler
    ): OkHttpClient {
        val logging = HttpLoggingInterceptor().apply {
            level = if (BuildConfig.DEBUG) HttpLoggingInterceptor.Level.BASIC else HttpLoggingInterceptor.Level.NONE
            redactHeader("Authorization")
            redactHeader("Cookie")
        }
        return OkHttpClient.Builder()
            .connectTimeout(30, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .addInterceptor { chain ->
                val original = chain.request()
                // Only allow overriding base URL dynamically in debug builds.
                val reqUrl = if (BuildConfig.DEBUG) {
                    val targetBase = sessionStore.cachedBaseUrl.toHttpUrlOrNull()
                    if (targetBase != null) {
                        original.url.newBuilder()
                            .scheme(targetBase.scheme)
                            .host(targetBase.host)
                            .port(targetBase.port)
                            .build()
                    } else original.url
                } else original.url
                val builder = original.newBuilder().url(reqUrl)
                val token = sessionStore.cachedToken
                if (!token.isNullOrBlank()) {
                    builder.header("Authorization", "Bearer $token")
                }
                val response = chain.proceed(builder.build())
                if (!token.isNullOrBlank()) {
                    sessionExpiryHandler.notifyIfExpired(original.url.encodedPath, response.code)
                }
                response
            }
            .addInterceptor(logging)
            .build()
    }

    @Provides
    @Singleton
    @Named("storage")
    fun provideStorageOkHttpClient(): OkHttpClient =
        OkHttpClient.Builder()
            .connectTimeout(20, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS)
            .writeTimeout(60, TimeUnit.SECONDS)
            .build()

    @Provides
    @Singleton
    fun provideApi(client: OkHttpClient, gson: Gson): TripLedgerApi =
        Retrofit.Builder()
            .baseUrl(BuildConfig.DEFAULT_BASE_URL)
            .client(client)
            .addConverterFactory(GsonConverterFactory.create(gson))
            .build()
            .create(TripLedgerApi::class.java)

    @Provides
    @Singleton
    fun provideWorkManager(@ApplicationContext context: Context): WorkManager =
        WorkManager.getInstance(context)
}
