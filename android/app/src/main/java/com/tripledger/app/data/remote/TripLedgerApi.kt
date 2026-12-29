package com.tripledger.app.data.remote

import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Path
import retrofit2.http.Query

interface TripLedgerApi {
    // Auth
    @POST("auth/register")
    suspend fun register(@Body body: RegisterDto): AuthResponseDto

    @POST("auth/login")
    suspend fun login(@Body body: LoginDto): AuthResponseDto

    @POST("auth/logout")
    suspend fun logout(): Map<String, Boolean>

    @POST("auth/recover")
    suspend fun recover(@Body body: RecoverDto): RecoverResponseDto

    @POST("auth/reset-password")
    suspend fun resetPassword(@Body body: ResetPasswordDto): Map<String, Boolean>

    @GET("auth/me")
    suspend fun getMe(): UserDto

    @PATCH("auth/me")
    suspend fun updateMe(@Body body: UserUpdateDto): UserDto

    // Trips
    @GET("trips")
    suspend fun listTrips(): List<TripDto>

    @POST("trips")
    suspend fun createTrip(@Body body: TripCreateDto): TripDto

    @PATCH("trips/{tripId}")
    suspend fun updateTripBudget(@Path("tripId") tripId: String, @Body body: TripUpdateBudgetDto): TripDto

    @PATCH("trips/{tripId}")
    suspend fun updateTrip(@Path("tripId") tripId: String, @Body body: TripUpdateDto): TripDto

    @DELETE("trips/{tripId}")
    suspend fun deleteTrip(@Path("tripId") tripId: String): Map<String, Boolean>

    @PATCH("trips/{tripId}/members/me/budget")
    suspend fun updateMyPersonalBudget(@Path("tripId") tripId: String, @Body body: PersonalBudgetDto): TripMemberDto

    @POST("trips/{tripId}/status")
    suspend fun changeTripStatus(@Path("tripId") tripId: String, @Body body: TripStatusDto): TripDto

    @GET("trips/{tripId}/dashboard")
    suspend fun getDashboard(@Path("tripId") tripId: String): DashboardDto

    @GET("trips/{tripId}/reports/group")
    suspend fun getGroupReport(@Path("tripId") tripId: String): GroupReportDto

    @GET("trips/{tripId}/reports/individual")
    suspend fun getIndividualReport(
        @Path("tripId") tripId: String,
        @Query("member_id") memberId: String? = null
    ): IndividualReportDto

    @GET("trips/{tripId}/audit-logs")
    suspend fun getAuditLogs(@Path("tripId") tripId: String): List<AuditLogDto>

    // Members & Invitations
    @GET("trips/{tripId}/members")
    suspend fun listMembers(@Path("tripId") tripId: String): List<TripMemberDto>

    @DELETE("trips/{tripId}/members/{userId}")
    suspend fun removeMember(@Path("tripId") tripId: String, @Path("userId") userId: String): Map<String, Any>

    @GET("trips/{tripId}/invitations")
    suspend fun listInvitations(@Path("tripId") tripId: String): List<InvitationDto>

    @POST("trips/{tripId}/invitations")
    suspend fun createInvitation(@Path("tripId") tripId: String, @Body body: InvitationCreateDto): InvitationDto

    @POST("trips/{tripId}/invitations/{invId}/revoke")
    suspend fun revokeInvitation(@Path("tripId") tripId: String, @Path("invId") invId: String): InvitationDto

    @POST("invitations/accept")
    suspend fun acceptInvitation(@Body body: InvitationAcceptDto): TripMemberDto

    // Commitments & Contributions
    @GET("trips/{tripId}/commitments")
    suspend fun listCommitments(@Path("tripId") tripId: String): List<CommitmentDto>

    @POST("trips/{tripId}/commitments")
    suspend fun createCommitment(@Path("tripId") tripId: String, @Body body: CommitmentCreateDto): CommitmentDto

    @PATCH("trips/{tripId}/commitments/{commitmentId}/status")
    suspend fun updateCommitmentStatus(
        @Path("tripId") tripId: String,
        @Path("commitmentId") commitmentId: String,
        @Body body: CommitmentStatusDto
    ): CommitmentDto

    @GET("trips/{tripId}/contributions")
    suspend fun listContributions(@Path("tripId") tripId: String): List<ContributionDto>

    @POST("trips/{tripId}/contributions")
    suspend fun recordContribution(@Path("tripId") tripId: String, @Body body: ContributionCreateDto): ContributionDto

    @POST("trips/{tripId}/contributions/{contributionId}/refund")
    suspend fun refundContribution(
        @Path("tripId") tripId: String,
        @Path("contributionId") contributionId: String,
        @Body body: ContributionRefundDto
    ): ContributionDto

    // Common Trip Fund
    @POST("trips/{tripId}/fund")
    suspend fun createTripFund(@Path("tripId") tripId: String, @Body body: TripFundCreateDto): TripFundOverviewDto

    @GET("trips/{tripId}/fund")
    suspend fun getTripFund(@Path("tripId") tripId: String): Response<TripFundOverviewDto>

    @POST("trips/{tripId}/fund/contributions")
    suspend fun addFundContribution(
        @Path("tripId") tripId: String,
        @Body body: FundContributionDto
    ): FundTransactionDto

    @POST("trips/{tripId}/fund/provider-payments")
    suspend fun recordProviderPayment(
        @Path("tripId") tripId: String,
        @Body body: FundProviderPaymentDto
    ): FundTransactionDto

    @POST("trips/{tripId}/fund/refunds")
    suspend fun recordFundRefund(
        @Path("tripId") tripId: String,
        @Body body: FundRefundDto
    ): FundTransactionDto

    // Expenses (Response<T> on writes so SyncWorker can read HTTP 409 conflict bodies cleanly)
    @GET("trips/{tripId}/expenses")
    suspend fun listExpenses(
        @Path("tripId") tripId: String,
        @Query("scope") scope: String? = null
    ): List<ExpenseDto>

    @POST("trips/{tripId}/expenses")
    suspend fun createExpense(@Path("tripId") tripId: String, @Body body: ExpenseCreateDto): Response<ExpenseDto>

    @PUT("trips/{tripId}/expenses/{expenseId}")
    suspend fun updateExpense(
        @Path("tripId") tripId: String,
        @Path("expenseId") expenseId: String,
        @Body body: ExpenseUpdateDto
    ): Response<ExpenseDto>

    @POST("trips/{tripId}/expenses/{expenseId}/convert-scope")
    suspend fun convertExpenseScope(
        @Path("tripId") tripId: String,
        @Path("expenseId") expenseId: String,
        @Body body: ExpenseConvertScopeDto
    ): ExpenseDto

    @POST("trips/{tripId}/expenses/{expenseId}/reconcile")
    suspend fun reconcileExpense(
        @Path("tripId") tripId: String,
        @Path("expenseId") expenseId: String,
        @Body body: ReconcileExpenseDto
    ): ExpenseDto

    @POST("trips/{tripId}/expenses/{expenseId}/void")
    suspend fun voidExpense(
        @Path("tripId") tripId: String,
        @Path("expenseId") expenseId: String,
        @Body body: ExpenseVoidDto
    ): ExpenseDto

    @POST("trips/{tripId}/expenses/{expenseId}/refund")
    suspend fun refundExpense(
        @Path("tripId") tripId: String,
        @Path("expenseId") expenseId: String,
        @Body body: ExpenseRefundDto
    ): ExpenseDto

    // Balances & Settlements
    @GET("trips/{tripId}/balances")
    suspend fun getBalances(@Path("tripId") tripId: String): BalancesResponseDto

    @GET("trips/{tripId}/settlements")
    suspend fun listSettlements(@Path("tripId") tripId: String): List<SettlementDto>

    @POST("trips/{tripId}/settlements")
    suspend fun recordSettlement(@Path("tripId") tripId: String, @Body body: SettlementCreateDto): SettlementDto

    @POST("trips/{tripId}/settlements/{settlementId}/confirm")
    suspend fun confirmSettlement(
        @Path("tripId") tripId: String,
        @Path("settlementId") settlementId: String,
        @Body body: SettlementConfirmDto
    ): SettlementDto

    // Google Drive OAuth
    @POST("trips/{tripId}/drive/connect-url")
    suspend fun createDriveConnectUrl(@Path("tripId") tripId: String): DriveConnectUrlDto

    @GET("trips/{tripId}/drive/status")
    suspend fun getDriveStatus(@Path("tripId") tripId: String): DriveConnectionStatusDto

    @DELETE("trips/{tripId}/drive")
    suspend fun disconnectDrive(@Path("tripId") tripId: String): Map<String, Any>

    // Trip Memories
    @POST("trips/{tripId}/memories/upload-url")
    suspend fun requestMemoryUploadUrl(
        @Path("tripId") tripId: String,
        @Body body: MediaUploadUrlRequestDto
    ): MediaUploadUrlResponseDto

    @GET("trips/{tripId}/memories/{memoryId}/download-url")
    suspend fun getMemoryDownloadUrl(
        @Path("tripId") tripId: String,
        @Path("memoryId") memoryId: String
    ): MediaDownloadUrlResponseDto

    @GET("trips/{tripId}/memories")
    suspend fun listMemories(@Path("tripId") tripId: String): List<TripMemoryDto>

    @POST("trips/{tripId}/memories")
    suspend fun createMemory(@Path("tripId") tripId: String, @Body body: TripMemoryCreateDto): TripMemoryDto

    @DELETE("trips/{tripId}/memories/{memoryId}")
    suspend fun deleteMemory(@Path("tripId") tripId: String, @Path("memoryId") memoryId: String): Map<String, Boolean>

    // Trip Tickets
    @POST("trips/{tripId}/tickets/upload-url")
    suspend fun requestTicketUploadUrl(
        @Path("tripId") tripId: String,
        @Body body: MediaUploadUrlRequestDto
    ): MediaUploadUrlResponseDto

    @GET("trips/{tripId}/tickets/{ticketId}/download-url")
    suspend fun getTicketDownloadUrl(
        @Path("tripId") tripId: String,
        @Path("ticketId") ticketId: String
    ): MediaDownloadUrlResponseDto

    @GET("trips/{tripId}/tickets")
    suspend fun listTickets(@Path("tripId") tripId: String): List<TripTicketDto>

    @POST("trips/{tripId}/tickets")
    suspend fun createTicket(@Path("tripId") tripId: String, @Body body: TripTicketCreateDto): TripTicketDto

    @DELETE("trips/{tripId}/tickets/{ticketId}")
    suspend fun deleteTicket(@Path("tripId") tripId: String, @Path("ticketId") ticketId: String): Map<String, Boolean>

    // Trip Plan Stops
    @GET("trips/{tripId}/stops")
    suspend fun listStops(@Path("tripId") tripId: String): List<TripStopDto>

    @POST("trips/{tripId}/stops")
    suspend fun createStop(@Path("tripId") tripId: String, @Body body: TripStopCreateDto): TripStopDto

    @PATCH("trips/{tripId}/stops/{stopId}")
    suspend fun updateStop(
        @Path("tripId") tripId: String,
        @Path("stopId") stopId: String,
        @Body body: TripStopUpdateDto
    ): TripStopDto

    @DELETE("trips/{tripId}/stops/{stopId}")
    suspend fun deleteStop(@Path("tripId") tripId: String, @Path("stopId") stopId: String): Map<String, Boolean>

    @POST("trips/{tripId}/stops/{stopId}/move")
    suspend fun moveStop(
        @Path("tripId") tripId: String,
        @Path("stopId") stopId: String,
        @Body body: MoveStopDto
    ): List<TripStopDto>
}
