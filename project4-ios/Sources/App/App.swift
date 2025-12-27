// UbiWell Enterprise iOS Health Monitor v2.0
// SwiftUI + MVVM + Combine + HealthKit + CoreML

// MARK: - Package.swift
// swift-tools-version:5.9
/*
import PackageDescription

let package = Package(
    name: "UbiWellHealth",
    platforms: [.iOS(.v16)],
    products: [.library(name: "UbiWellHealth", targets: ["UbiWellHealth"])],
    dependencies: [],
    targets: [.target(name: "UbiWellHealth", dependencies: [])]
)
*/

import Foundation
import Combine
import SwiftUI

// MARK: - Configuration

struct AppConfig {
    static let apiBaseURL = ProcessInfo.processInfo.environment["API_URL"] ?? "http://localhost:8000/api/v1"
    static let healthKitEnabled = true
    static let syncInterval: TimeInterval = 300 // 5 minutes
    static let maxRetries = 3
    static let cacheExpiry: TimeInterval = 3600
}

// MARK: - Models

enum VitalType: String, Codable, CaseIterable, Identifiable {
    case heartRate = "heart_rate"
    case bloodPressureSystolic = "blood_pressure_systolic"
    case bloodPressureDiastolic = "blood_pressure_diastolic"
    case temperature = "temperature"
    case oxygenSaturation = "oxygen_saturation"
    case respiratoryRate = "respiratory_rate"
    case weight = "weight"
    case glucose = "glucose"
    case steps = "steps"
    case sleepDuration = "sleep_duration"
    case hrv = "hrv"
    
    var id: String { rawValue }
    
    var displayName: String {
        switch self {
        case .heartRate: return "Heart Rate"
        case .bloodPressureSystolic: return "Blood Pressure (Sys)"
        case .bloodPressureDiastolic: return "Blood Pressure (Dia)"
        case .temperature: return "Temperature"
        case .oxygenSaturation: return "Oxygen Saturation"
        case .respiratoryRate: return "Respiratory Rate"
        case .weight: return "Weight"
        case .glucose: return "Blood Glucose"
        case .steps: return "Steps"
        case .sleepDuration: return "Sleep Duration"
        case .hrv: return "Heart Rate Variability"
        }
    }
    
    var unit: String {
        switch self {
        case .heartRate: return "bpm"
        case .bloodPressureSystolic, .bloodPressureDiastolic: return "mmHg"
        case .temperature: return "°F"
        case .oxygenSaturation: return "%"
        case .respiratoryRate: return "breaths/min"
        case .weight: return "kg"
        case .glucose: return "mg/dL"
        case .steps: return "steps"
        case .sleepDuration: return "hours"
        case .hrv: return "ms"
        }
    }
    
    var icon: String {
        switch self {
        case .heartRate: return "heart.fill"
        case .bloodPressureSystolic, .bloodPressureDiastolic: return "stethoscope"
        case .temperature: return "thermometer"
        case .oxygenSaturation: return "lungs.fill"
        case .respiratoryRate: return "wind"
        case .weight: return "scalemass.fill"
        case .glucose: return "drop.fill"
        case .steps: return "figure.walk"
        case .sleepDuration: return "moon.fill"
        case .hrv: return "waveform.path.ecg"
        }
    }
    
    var normalRange: ClosedRange<Double>? {
        switch self {
        case .heartRate: return 60...100
        case .bloodPressureSystolic: return 90...120
        case .bloodPressureDiastolic: return 60...80
        case .temperature: return 97...99
        case .oxygenSaturation: return 95...100
        case .respiratoryRate: return 12...20
        case .glucose: return 70...100
        case .sleepDuration: return 7...9
        case .hrv: return 20...100
        default: return nil
        }
    }
}

enum VitalStatus: String, Codable {
    case normal, low, high, criticalLow = "critical_low", criticalHigh = "critical_high", recorded
    
    var color: Color {
        switch self {
        case .normal: return .green
        case .low, .high: return .orange
        case .criticalLow, .criticalHigh: return .red
        case .recorded: return .gray
        }
    }
}

struct Vital: Identifiable, Codable {
    let id: String
    let userId: String
    let vitalType: VitalType
    let value: Double
    let unit: String
    let source: String
    let deviceId: String?
    let isAnomaly: Bool
    let anomalyScore: Double?
    let status: VitalStatus
    let recordedAt: Date
    let createdAt: Date
    
    enum CodingKeys: String, CodingKey {
        case id, value, unit, source, status
        case userId = "user_id"
        case vitalType = "vital_type"
        case deviceId = "device_id"
        case isAnomaly = "is_anomaly"
        case anomalyScore = "anomaly_score"
        case recordedAt = "recorded_at"
        case createdAt = "created_at"
    }
}

struct VitalSummary: Codable {
    let count: Int
    let avg: Double?
    let min: Double?
    let max: Double?
    let lastReading: Date?
    let anomalies: Int
    let status: VitalStatus
    let unit: String
    
    enum CodingKeys: String, CodingKey {
        case count, avg, min, max, anomalies, status, unit
        case lastReading = "last_reading"
    }
}

struct HealthSummary: Codable {
    let period: String
    let userId: String
    let vitals: [String: VitalSummary]
    let totalRecords: Int
    let totalAnomalies: Int
    let lastUpdated: Date?
    
    enum CodingKeys: String, CodingKey {
        case period, vitals
        case userId = "user_id"
        case totalRecords = "total_records"
        case totalAnomalies = "total_anomalies"
        case lastUpdated = "last_updated"
    }
}

struct TrendPoint: Codable, Identifiable {
    var id: String { timestamp.description }
    let timestamp: Date
    let avg: Double?
    let min: Double?
    let max: Double?
    let count: Int
    let anomalies: Int
}

struct Insight: Identifiable, Codable {
    let id: String
    let type: String
    let severity: String
    let title: String
    let message: String
    let vitalType: String?
    let isRead: Bool
    let createdAt: Date
    
    enum CodingKeys: String, CodingKey {
        case id, type, severity, title, message
        case vitalType = "vital_type"
        case isRead = "is_read"
        case createdAt = "created_at"
    }
    
    var severityColor: Color {
        switch severity {
        case "critical": return .red
        case "warning": return .orange
        default: return .blue
        }
    }
}

struct User: Codable {
    let id: String
    let email: String
    let name: String
    let roles: [String]
    let createdAt: Date
    
    enum CodingKeys: String, CodingKey {
        case id, email, name, roles
        case createdAt = "created_at"
    }
}

// MARK: - API Response

struct APIResponse<T: Codable>: Codable {
    let success: Bool
    let data: T?
    let error: APIError?
}

struct APIError: Codable, Error {
    let code: String
    let message: String
}

struct PaginatedResponse<T: Codable>: Codable {
    let items: [T]
    let total: Int
    let limit: Int
    let offset: Int
    let hasMore: Bool
    
    enum CodingKeys: String, CodingKey {
        case items, total, limit, offset
        case hasMore = "has_more"
    }
}

// MARK: - Networking

enum NetworkError: Error, LocalizedError {
    case invalidURL
    case invalidResponse
    case unauthorized
    case serverError(Int)
    case decodingError(Error)
    case networkError(Error)
    
    var errorDescription: String? {
        switch self {
        case .invalidURL: return "Invalid URL"
        case .invalidResponse: return "Invalid response"
        case .unauthorized: return "Please log in again"
        case .serverError(let code): return "Server error: \(code)"
        case .decodingError: return "Data parsing error"
        case .networkError(let error): return error.localizedDescription
        }
    }
}

class APIClient {
    static let shared = APIClient()
    
    private let baseURL: URL
    private let session: URLSession
    private let decoder: JSONDecoder
    private let encoder: JSONEncoder
    
    var accessToken: String? {
        didSet { UserDefaults.standard.set(accessToken, forKey: "accessToken") }
    }
    
    private init() {
        baseURL = URL(string: AppConfig.apiBaseURL)!
        
        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 30
        config.waitsForConnectivity = true
        session = URLSession(configuration: config)
        
        decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        
        encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        
        accessToken = UserDefaults.standard.string(forKey: "accessToken")
    }
    
    func request<T: Codable>(_ endpoint: String, method: String = "GET", body: Encodable? = nil, params: [String: String]? = nil) async throws -> T {
        var urlComponents = URLComponents(url: baseURL.appendingPathComponent(endpoint), resolvingAgainstBaseURL: true)!
        
        if let params = params {
            urlComponents.queryItems = params.map { URLQueryItem(name: $0.key, value: $0.value) }
        }
        
        guard let url = urlComponents.url else { throw NetworkError.invalidURL }
        
        var request = URLRequest(url: url)
        request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        
        if let token = accessToken {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
        
        if let body = body {
            request.httpBody = try encoder.encode(body)
        }
        
        let (data, response) = try await session.data(for: request)
        
        guard let httpResponse = response as? HTTPURLResponse else {
            throw NetworkError.invalidResponse
        }
        
        switch httpResponse.statusCode {
        case 200...299:
            do {
                let apiResponse = try decoder.decode(APIResponse<T>.self, from: data)
                if let responseData = apiResponse.data {
                    return responseData
                }
                throw NetworkError.invalidResponse
            } catch {
                throw NetworkError.decodingError(error)
            }
        case 401:
            throw NetworkError.unauthorized
        default:
            throw NetworkError.serverError(httpResponse.statusCode)
        }
    }
    
    func get<T: Codable>(_ endpoint: String, params: [String: String]? = nil) async throws -> T {
        try await request(endpoint, params: params)
    }
    
    func post<T: Codable, B: Encodable>(_ endpoint: String, body: B) async throws -> T {
        try await request(endpoint, method: "POST", body: body)
    }
    
    func put<T: Codable, B: Encodable>(_ endpoint: String, body: B) async throws -> T {
        try await request(endpoint, method: "PUT", body: body)
    }
    
    func delete<T: Codable>(_ endpoint: String) async throws -> T {
        try await request(endpoint, method: "DELETE")
    }
}

// MARK: - Repositories

protocol VitalsRepository {
    func fetchVitals(type: VitalType?, limit: Int, offset: Int) async throws -> PaginatedResponse<Vital>
    func fetchSummary(period: String) async throws -> HealthSummary
    func fetchTrends(type: VitalType, period: String, interval: String) async throws -> [TrendPoint]
    func createVital(_ vital: VitalCreate) async throws -> Vital
    func syncFromHealthKit() async throws -> Int
}

struct VitalCreate: Encodable {
    let vitalType: String
    let value: Double
    let unit: String?
    let source: String
    let recordedAt: Date?
    
    enum CodingKeys: String, CodingKey {
        case value, unit, source
        case vitalType = "vital_type"
        case recordedAt = "recorded_at"
    }
}

class DefaultVitalsRepository: VitalsRepository {
    private let api = APIClient.shared
    
    func fetchVitals(type: VitalType?, limit: Int, offset: Int) async throws -> PaginatedResponse<Vital> {
        var params = ["limit": String(limit), "offset": String(offset)]
        if let type = type {
            params["vital_type"] = type.rawValue
        }
        return try await api.get("/vitals", params: params)
    }
    
    func fetchSummary(period: String) async throws -> HealthSummary {
        try await api.get("/analytics/summary", params: ["period": period])
    }
    
    func fetchTrends(type: VitalType, period: String, interval: String) async throws -> [TrendPoint] {
        try await api.get("/analytics/trends", params: [
            "vital_type": type.rawValue,
            "period": period,
            "interval": interval
        ])
    }
    
    func createVital(_ vital: VitalCreate) async throws -> Vital {
        try await api.post("/vitals", body: vital)
    }
    
    func syncFromHealthKit() async throws -> Int {
        // HealthKit sync implementation would go here
        return 0
    }
}

// MARK: - ViewModels

@MainActor
class DashboardViewModel: ObservableObject {
    @Published var summary: HealthSummary?
    @Published var recentVitals: [Vital] = []
    @Published var selectedPeriod: String = "7d"
    @Published var isLoading = false
    @Published var error: Error?
    
    private let repository: VitalsRepository
    
    init(repository: VitalsRepository = DefaultVitalsRepository()) {
        self.repository = repository
    }
    
    func loadData() async {
        isLoading = true
        error = nil
        
        do {
            async let summaryTask = repository.fetchSummary(period: selectedPeriod)
            async let vitalsTask = repository.fetchVitals(type: nil, limit: 10, offset: 0)
            
            let (summary, vitals) = try await (summaryTask, vitalsTask)
            
            self.summary = summary
            self.recentVitals = vitals.items
        } catch {
            self.error = error
        }
        
        isLoading = false
    }
    
    func refresh() async {
        await loadData()
    }
}

@MainActor
class VitalDetailViewModel: ObservableObject {
    @Published var vitals: [Vital] = []
    @Published var trends: [TrendPoint] = []
    @Published var isLoading = false
    @Published var error: Error?
    
    let vitalType: VitalType
    private let repository: VitalsRepository
    
    init(vitalType: VitalType, repository: VitalsRepository = DefaultVitalsRepository()) {
        self.vitalType = vitalType
        self.repository = repository
    }
    
    func loadData(period: String = "7d") async {
        isLoading = true
        
        do {
            async let vitalsTask = repository.fetchVitals(type: vitalType, limit: 100, offset: 0)
            async let trendsTask = repository.fetchTrends(type: vitalType, period: period, interval: "daily")
            
            let (vitals, trends) = try await (vitalsTask, trendsTask)
            
            self.vitals = vitals.items
            self.trends = trends
        } catch {
            self.error = error
        }
        
        isLoading = false
    }
}

@MainActor
class AddVitalViewModel: ObservableObject {
    @Published var selectedType: VitalType = .heartRate
    @Published var value: String = ""
    @Published var isSaving = false
    @Published var error: Error?
    
    private let repository: VitalsRepository
    
    init(repository: VitalsRepository = DefaultVitalsRepository()) {
        self.repository = repository
    }
    
    func save() async -> Bool {
        guard let numValue = Double(value) else {
            error = NSError(domain: "", code: -1, userInfo: [NSLocalizedDescriptionKey: "Invalid value"])
            return false
        }
        
        isSaving = true
        
        do {
            let vital = VitalCreate(
                vitalType: selectedType.rawValue,
                value: numValue,
                unit: selectedType.unit,
                source: "manual",
                recordedAt: Date()
            )
            
            _ = try await repository.createVital(vital)
            isSaving = false
            return true
        } catch {
            self.error = error
            isSaving = false
            return false
        }
    }
}

// MARK: - Views

struct DashboardView: View {
    @StateObject private var viewModel = DashboardViewModel()
    @State private var showAddVital = false
    
    let periods = [("24h", "1d"), ("7 days", "7d"), ("30 days", "30d"), ("90 days", "90d")]
    
    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 20) {
                    // Period Selector
                    Picker("Period", selection: $viewModel.selectedPeriod) {
                        ForEach(periods, id: \.1) { period in
                            Text(period.0).tag(period.1)
                        }
                    }
                    .pickerStyle(.segmented)
                    .padding(.horizontal)
                    .onChange(of: viewModel.selectedPeriod) { _ in
                        Task { await viewModel.loadData() }
                    }
                    
                    // Summary Cards
                    if let summary = viewModel.summary {
                        HStack(spacing: 12) {
                            StatCard(title: "Records", value: "\(summary.totalRecords)", color: .blue)
                            StatCard(title: "Anomalies", value: "\(summary.totalAnomalies)", color: .red)
                            StatCard(title: "Types", value: "\(summary.vitals.count)", color: .green)
                        }
                        .padding(.horizontal)
                        
                        // Vitals Grid
                        LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 16) {
                            ForEach(Array(summary.vitals.keys.sorted()), id: \.self) { key in
                                if let vitalSummary = summary.vitals[key],
                                   let vitalType = VitalType(rawValue: key) {
                                    NavigationLink(destination: VitalDetailView(vitalType: vitalType)) {
                                        VitalSummaryCard(type: vitalType, summary: vitalSummary)
                                    }
                                }
                            }
                        }
                        .padding(.horizontal)
                    }
                    
                    // Recent Readings
                    if !viewModel.recentVitals.isEmpty {
                        VStack(alignment: .leading, spacing: 12) {
                            Text("Recent Readings")
                                .font(.headline)
                                .padding(.horizontal)
                            
                            ForEach(viewModel.recentVitals) { vital in
                                RecentVitalRow(vital: vital)
                            }
                        }
                    }
                }
                .padding(.vertical)
            }
            .navigationTitle("Health Dashboard")
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button(action: { showAddVital = true }) {
                        Image(systemName: "plus.circle.fill")
                    }
                }
            }
            .sheet(isPresented: $showAddVital) {
                AddVitalView()
            }
            .refreshable {
                await viewModel.refresh()
            }
            .task {
                await viewModel.loadData()
            }
            .overlay {
                if viewModel.isLoading && viewModel.summary == nil {
                    ProgressView()
                }
            }
        }
    }
}

struct StatCard: View {
    let title: String
    let value: String
    let color: Color
    
    var body: some View {
        VStack(spacing: 4) {
            Text(value)
                .font(.title2.bold())
                .foregroundColor(color)
            Text(title)
                .font(.caption)
                .foregroundColor(.secondary)
        }
        .frame(maxWidth: .infinity)
        .padding()
        .background(color.opacity(0.1))
        .cornerRadius(12)
    }
}

struct VitalSummaryCard: View {
    let type: VitalType
    let summary: VitalSummary
    
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Image(systemName: type.icon)
                    .foregroundColor(summary.status.color)
                Text(type.displayName)
                    .font(.caption)
                    .lineLimit(1)
            }
            
            HStack(alignment: .firstTextBaseline, spacing: 2) {
                Text(summary.avg.map { String(format: "%.1f", $0) } ?? "--")
                    .font(.title2.bold())
                Text(summary.unit)
                    .font(.caption)
                    .foregroundColor(.secondary)
            }
            
            HStack {
                Text("Min: \(summary.min.map { String(format: "%.0f", $0) } ?? "--")")
                Spacer()
                Text("Max: \(summary.max.map { String(format: "%.0f", $0) } ?? "--")")
            }
            .font(.caption2)
            .foregroundColor(.secondary)
            
            if summary.anomalies > 0 {
                Label("\(summary.anomalies) anomalies", systemImage: "exclamationmark.triangle.fill")
                    .font(.caption2)
                    .foregroundColor(.orange)
            }
        }
        .padding()
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color(.systemBackground))
        .cornerRadius(12)
        .shadow(color: .black.opacity(0.05), radius: 5, y: 2)
    }
}

struct RecentVitalRow: View {
    let vital: Vital
    
    var body: some View {
        HStack {
            Image(systemName: vital.vitalType.icon)
                .foregroundColor(vital.status.color)
                .frame(width: 30)
            
            VStack(alignment: .leading) {
                Text(vital.vitalType.displayName)
                    .font(.subheadline)
                Text(vital.recordedAt, style: .relative)
                    .font(.caption)
                    .foregroundColor(.secondary)
            }
            
            Spacer()
            
            VStack(alignment: .trailing) {
                Text("\(vital.value, specifier: "%.1f") \(vital.unit)")
                    .font(.subheadline.bold())
                if vital.isAnomaly {
                    Label("Anomaly", systemImage: "exclamationmark.triangle.fill")
                        .font(.caption2)
                        .foregroundColor(.orange)
                }
            }
        }
        .padding()
        .background(Color(.systemBackground))
        .cornerRadius(8)
        .padding(.horizontal)
    }
}

struct VitalDetailView: View {
    @StateObject private var viewModel: VitalDetailViewModel
    @State private var selectedPeriod = "7d"
    
    init(vitalType: VitalType) {
        _viewModel = StateObject(wrappedValue: VitalDetailViewModel(vitalType: vitalType))
    }
    
    var body: some View {
        ScrollView {
            VStack(spacing: 20) {
                // Period Selector
                Picker("Period", selection: $selectedPeriod) {
                    Text("7d").tag("7d")
                    Text("30d").tag("30d")
                    Text("90d").tag("90d")
                }
                .pickerStyle(.segmented)
                .padding(.horizontal)
                .onChange(of: selectedPeriod) { period in
                    Task { await viewModel.loadData(period: period) }
                }
                
                // Trend Chart
                if !viewModel.trends.isEmpty {
                    TrendChartView(trends: viewModel.trends, unit: viewModel.vitalType.unit)
                        .frame(height: 200)
                        .padding()
                }
                
                // Recent Readings
                LazyVStack(spacing: 8) {
                    ForEach(viewModel.vitals) { vital in
                        RecentVitalRow(vital: vital)
                    }
                }
            }
            .padding(.vertical)
        }
        .navigationTitle(viewModel.vitalType.displayName)
        .task {
            await viewModel.loadData()
        }
        .overlay {
            if viewModel.isLoading && viewModel.vitals.isEmpty {
                ProgressView()
            }
        }
    }
}

struct TrendChartView: View {
    let trends: [TrendPoint]
    let unit: String
    
    var body: some View {
        GeometryReader { geometry in
            let values = trends.compactMap { $0.avg }
            guard let minVal = values.min(), let maxVal = values.max(), maxVal > minVal else {
                return AnyView(Text("No data").foregroundColor(.secondary))
            }
            
            let range = maxVal - minVal
            let width = geometry.size.width
            let height = geometry.size.height
            let step = width / CGFloat(max(1, trends.count - 1))
            
            return AnyView(
                ZStack {
                    // Grid lines
                    ForEach(0..<5) { i in
                        Path { path in
                            let y = height * CGFloat(i) / 4
                            path.move(to: CGPoint(x: 0, y: y))
                            path.addLine(to: CGPoint(x: width, y: y))
                        }
                        .stroke(Color.gray.opacity(0.2), lineWidth: 1)
                    }
                    
                    // Line chart
                    Path { path in
                        var started = false
                        for (index, point) in trends.enumerated() {
                            guard let avg = point.avg else { continue }
                            let x = CGFloat(index) * step
                            let y = height - ((CGFloat(avg - minVal) / CGFloat(range)) * height)
                            
                            if !started {
                                path.move(to: CGPoint(x: x, y: y))
                                started = true
                            } else {
                                path.addLine(to: CGPoint(x: x, y: y))
                            }
                        }
                    }
                    .stroke(Color.blue, lineWidth: 2)
                    
                    // Data points
                    ForEach(Array(trends.enumerated()), id: \.element.id) { index, point in
                        if let avg = point.avg {
                            let x = CGFloat(index) * step
                            let y = height - ((CGFloat(avg - minVal) / CGFloat(range)) * height)
                            
                            Circle()
                                .fill(point.anomalies > 0 ? Color.orange : Color.blue)
                                .frame(width: 8, height: 8)
                                .position(x: x, y: y)
                        }
                    }
                }
            )
        }
        .background(Color(.systemGray6))
        .cornerRadius(12)
    }
}

struct AddVitalView: View {
    @Environment(\.dismiss) private var dismiss
    @StateObject private var viewModel = AddVitalViewModel()
    
    var body: some View {
        NavigationStack {
            Form {
                Picker("Vital Type", selection: $viewModel.selectedType) {
                    ForEach(VitalType.allCases) { type in
                        Label(type.displayName, systemImage: type.icon)
                            .tag(type)
                    }
                }
                
                HStack {
                    TextField("Value", text: $viewModel.value)
                        .keyboardType(.decimalPad)
                    Text(viewModel.selectedType.unit)
                        .foregroundColor(.secondary)
                }
                
                if let range = viewModel.selectedType.normalRange {
                    Text("Normal range: \(String(format: "%.0f", range.lowerBound)) - \(String(format: "%.0f", range.upperBound)) \(viewModel.selectedType.unit)")
                        .font(.caption)
                        .foregroundColor(.secondary)
                }
            }
            .navigationTitle("Add Reading")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        Task {
                            if await viewModel.save() {
                                dismiss()
                            }
                        }
                    }
                    .disabled(viewModel.value.isEmpty || viewModel.isSaving)
                }
            }
            .alert("Error", isPresented: .constant(viewModel.error != nil)) {
                Button("OK") { viewModel.error = nil }
            } message: {
                Text(viewModel.error?.localizedDescription ?? "")
            }
        }
    }
}

// MARK: - App Entry Point

@main
struct UbiWellApp: App {
    var body: some Scene {
        WindowGroup {
            DashboardView()
        }
    }
}
