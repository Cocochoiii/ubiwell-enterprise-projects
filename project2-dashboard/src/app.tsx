// UbiWell Enterprise Analytics Dashboard v2.0
// Production-grade React 18 + TypeScript + Redux Toolkit

// =============================================================================
// src/types/index.ts - Type Definitions
// =============================================================================

export interface User {
  id: string;
  email: string;
  name: string;
  roles: string[];
  avatar_url?: string;
  created_at: string;
}

export interface AuthState {
  user: User | null;
  accessToken: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
}

export interface Vital {
  id: string;
  user_id: string;
  vital_type: VitalType;
  value: number;
  unit: string;
  source: string;
  device_id?: string;
  is_anomaly: boolean;
  anomaly_score?: number;
  status: VitalStatus;
  recorded_at: string;
  created_at: string;
}

export type VitalType = 
  | 'heart_rate' | 'blood_pressure_systolic' | 'blood_pressure_diastolic'
  | 'temperature' | 'oxygen_saturation' | 'respiratory_rate'
  | 'weight' | 'glucose' | 'steps' | 'sleep_duration' | 'stress_level' | 'hrv';

export type VitalStatus = 'normal' | 'low' | 'high' | 'critical_low' | 'critical_high' | 'recorded';

export interface VitalStats {
  vital_type: string;
  period: string;
  count: number;
  statistics: {
    avg: number | null;
    min: number | null;
    max: number | null;
    std: number | null;
    median: number | null;
  };
  trend: 'increasing' | 'decreasing' | 'stable' | 'unknown';
  anomaly_count: number;
  unit: string;
  normal_range: { min: number | null; max: number | null };
}

export interface TrendPoint {
  timestamp: string;
  avg: number | null;
  min: number | null;
  max: number | null;
  count: number;
  anomalies: number;
}

export interface HealthSummary {
  period: string;
  user_id: string;
  vitals: Record<string, VitalSummary>;
  total_records: number;
  total_anomalies: number;
  last_updated: string | null;
}

export interface VitalSummary {
  count: number;
  avg: number | null;
  min: number | null;
  max: number | null;
  last_reading: string | null;
  anomalies: number;
  status: VitalStatus;
  unit: string;
}

export interface Insight {
  id: string;
  user_id: string;
  type: string;
  severity: 'info' | 'warning' | 'critical';
  title: string;
  message: string;
  vital_type?: string;
  is_read: boolean;
  created_at: string;
}

export interface APIResponse<T> {
  success: boolean;
  data: T;
  meta?: Record<string, any>;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

// =============================================================================
// src/utils/api.ts - API Client
// =============================================================================

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';

interface RequestOptions extends RequestInit {
  params?: Record<string, string | number | boolean | undefined>;
}

class APIClient {
  private baseUrl: string;
  private accessToken: string | null = null;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  setAccessToken(token: string | null) {
    this.accessToken = token;
  }

  private buildUrl(endpoint: string, params?: Record<string, any>): string {
    const url = new URL(`${this.baseUrl}${endpoint}`);
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined && value !== null) {
          url.searchParams.append(key, String(value));
        }
      });
    }
    return url.toString();
  }

  private async request<T>(endpoint: string, options: RequestOptions = {}): Promise<T> {
    const { params, ...fetchOptions } = options;
    const url = this.buildUrl(endpoint, params);

    const headers: HeadersInit = {
      'Content-Type': 'application/json',
      ...options.headers,
    };

    if (this.accessToken) {
      headers['Authorization'] = `Bearer ${this.accessToken}`;
    }

    try {
      const response = await fetch(url, { ...fetchOptions, headers });

      if (response.status === 401) {
        // Token expired, trigger refresh
        window.dispatchEvent(new CustomEvent('auth:unauthorized'));
      }

      if (!response.ok) {
        const error = await response.json().catch(() => ({ message: 'Request failed' }));
        throw new Error(error.error?.message || error.message || 'Request failed');
      }

      return response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw error;
    }
  }

  async get<T>(endpoint: string, params?: Record<string, any>): Promise<T> {
    return this.request<T>(endpoint, { method: 'GET', params });
  }

  async post<T>(endpoint: string, data?: any): Promise<T> {
    return this.request<T>(endpoint, { method: 'POST', body: JSON.stringify(data) });
  }

  async put<T>(endpoint: string, data?: any): Promise<T> {
    return this.request<T>(endpoint, { method: 'PUT', body: JSON.stringify(data) });
  }

  async delete<T>(endpoint: string): Promise<T> {
    return this.request<T>(endpoint, { method: 'DELETE' });
  }
}

export const api = new APIClient(API_BASE);

// =============================================================================
// src/store/slices/authSlice.ts - Auth State Management
// =============================================================================

import { createSlice, createAsyncThunk, PayloadAction } from '@reduxjs/toolkit';

export const login = createAsyncThunk(
  'auth/login',
  async (credentials: { email: string; password: string }, { rejectWithValue }) => {
    try {
      const response = await api.post<APIResponse<{
        access_token: string;
        refresh_token: string;
        user: User;
      }>>('/auth/login', credentials);
      
      api.setAccessToken(response.data.access_token);
      localStorage.setItem('access_token', response.data.access_token);
      localStorage.setItem('refresh_token', response.data.refresh_token);
      
      return response.data;
    } catch (error: any) {
      return rejectWithValue(error.message);
    }
  }
);

export const logout = createAsyncThunk('auth/logout', async () => {
  try {
    await api.post('/auth/logout');
  } finally {
    api.setAccessToken(null);
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
  }
});

export const refreshToken = createAsyncThunk('auth/refresh', async (_, { rejectWithValue }) => {
  try {
    const refresh = localStorage.getItem('refresh_token');
    if (!refresh) throw new Error('No refresh token');
    
    const response = await api.post<APIResponse<{
      access_token: string;
      refresh_token: string;
    }>>('/auth/refresh', { refresh_token: refresh });
    
    api.setAccessToken(response.data.access_token);
    localStorage.setItem('access_token', response.data.access_token);
    localStorage.setItem('refresh_token', response.data.refresh_token);
    
    return response.data;
  } catch (error: any) {
    return rejectWithValue(error.message);
  }
});

const initialState: AuthState = {
  user: null,
  accessToken: localStorage.getItem('access_token'),
  refreshToken: localStorage.getItem('refresh_token'),
  isAuthenticated: !!localStorage.getItem('access_token'),
  isLoading: false,
  error: null,
};

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    clearError: (state) => { state.error = null; },
    setUser: (state, action: PayloadAction<User>) => { state.user = action.payload; },
  },
  extraReducers: (builder) => {
    builder
      .addCase(login.pending, (state) => { state.isLoading = true; state.error = null; })
      .addCase(login.fulfilled, (state, action) => {
        state.isLoading = false;
        state.isAuthenticated = true;
        state.user = action.payload.user;
        state.accessToken = action.payload.access_token;
        state.refreshToken = action.payload.refresh_token;
      })
      .addCase(login.rejected, (state, action) => {
        state.isLoading = false;
        state.error = action.payload as string;
      })
      .addCase(logout.fulfilled, (state) => {
        state.user = null;
        state.accessToken = null;
        state.refreshToken = null;
        state.isAuthenticated = false;
      })
      .addCase(refreshToken.fulfilled, (state, action) => {
        state.accessToken = action.payload.access_token;
        state.refreshToken = action.payload.refresh_token;
      })
      .addCase(refreshToken.rejected, (state) => {
        state.user = null;
        state.accessToken = null;
        state.refreshToken = null;
        state.isAuthenticated = false;
      });
  },
});

export const { clearError, setUser } = authSlice.actions;
export default authSlice.reducer;

// =============================================================================
// src/store/slices/vitalsSlice.ts - Vitals State Management
// =============================================================================

interface VitalsState {
  vitals: Vital[];
  summary: HealthSummary | null;
  statistics: Record<string, VitalStats>;
  trends: Record<string, TrendPoint[]>;
  isLoading: boolean;
  error: string | null;
}

export const fetchVitals = createAsyncThunk(
  'vitals/fetch',
  async (params: { vital_type?: string; limit?: number; offset?: number } = {}) => {
    const response = await api.get<APIResponse<PaginatedResponse<Vital>>>('/vitals', params);
    return response.data;
  }
);

export const fetchSummary = createAsyncThunk(
  'vitals/fetchSummary',
  async (period: string = '7d') => {
    const response = await api.get<APIResponse<HealthSummary>>('/analytics/summary', { period });
    return response.data;
  }
);

export const fetchStatistics = createAsyncThunk(
  'vitals/fetchStatistics',
  async ({ vital_type, period }: { vital_type: string; period: string }) => {
    const response = await api.get<APIResponse<VitalStats>>('/analytics/statistics', { vital_type, period });
    return { vital_type, stats: response.data };
  }
);

export const fetchTrends = createAsyncThunk(
  'vitals/fetchTrends',
  async ({ vital_type, period, interval }: { vital_type: string; period: string; interval: string }) => {
    const response = await api.get<APIResponse<TrendPoint[]>>('/analytics/trends', { vital_type, period, interval });
    return { vital_type, trends: response.data };
  }
);

export const createVital = createAsyncThunk(
  'vitals/create',
  async (vital: Partial<Vital>) => {
    const response = await api.post<APIResponse<Vital>>('/vitals', vital);
    return response.data;
  }
);

const vitalsInitialState: VitalsState = {
  vitals: [],
  summary: null,
  statistics: {},
  trends: {},
  isLoading: false,
  error: null,
};

const vitalsSlice = createSlice({
  name: 'vitals',
  initialState: vitalsInitialState,
  reducers: {},
  extraReducers: (builder) => {
    builder
      .addCase(fetchVitals.pending, (state) => { state.isLoading = true; })
      .addCase(fetchVitals.fulfilled, (state, action) => {
        state.isLoading = false;
        state.vitals = action.payload.items;
      })
      .addCase(fetchVitals.rejected, (state, action) => {
        state.isLoading = false;
        state.error = action.error.message || 'Failed to fetch vitals';
      })
      .addCase(fetchSummary.fulfilled, (state, action) => { state.summary = action.payload; })
      .addCase(fetchStatistics.fulfilled, (state, action) => {
        state.statistics[action.payload.vital_type] = action.payload.stats;
      })
      .addCase(fetchTrends.fulfilled, (state, action) => {
        state.trends[action.payload.vital_type] = action.payload.trends;
      })
      .addCase(createVital.fulfilled, (state, action) => {
        state.vitals.unshift(action.payload);
      });
  },
});

export const vitalsReducer = vitalsSlice.reducer;

// =============================================================================
// src/store/index.ts - Store Configuration
// =============================================================================

import { configureStore } from '@reduxjs/toolkit';

export const store = configureStore({
  reducer: {
    auth: authSlice.reducer,
    vitals: vitalsSlice.reducer,
  },
  middleware: (getDefaultMiddleware) =>
    getDefaultMiddleware({
      serializableCheck: false,
    }),
});

export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;

// =============================================================================
// src/hooks/useVitals.ts - Custom Hooks
// =============================================================================

import { useCallback, useEffect } from 'react';
import { useDispatch, useSelector } from 'react-redux';

export function useVitals(vitalType?: string) {
  const dispatch = useDispatch<AppDispatch>();
  const { vitals, summary, statistics, trends, isLoading, error } = useSelector(
    (state: RootState) => state.vitals
  );

  const loadVitals = useCallback((params?: any) => {
    dispatch(fetchVitals(params));
  }, [dispatch]);

  const loadSummary = useCallback((period: string = '7d') => {
    dispatch(fetchSummary(period));
  }, [dispatch]);

  const loadStatistics = useCallback((vital_type: string, period: string = '7d') => {
    dispatch(fetchStatistics({ vital_type, period }));
  }, [dispatch]);

  const loadTrends = useCallback((vital_type: string, period: string = '7d', interval: string = 'daily') => {
    dispatch(fetchTrends({ vital_type, period, interval }));
  }, [dispatch]);

  const addVital = useCallback((vital: Partial<Vital>) => {
    return dispatch(createVital(vital));
  }, [dispatch]);

  useEffect(() => {
    loadSummary('7d');
  }, [loadSummary]);

  return {
    vitals,
    summary,
    statistics,
    trends,
    isLoading,
    error,
    loadVitals,
    loadSummary,
    loadStatistics,
    loadTrends,
    addVital,
  };
}

// =============================================================================
// src/components/charts/TrendChart.tsx - Trend Visualization
// =============================================================================

import React, { useMemo } from 'react';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  ResponsiveContainer, Area, AreaChart, ReferenceLine
} from 'recharts';

interface TrendChartProps {
  data: TrendPoint[];
  vitalType: string;
  normalRange?: { min: number | null; max: number | null };
  unit?: string;
  height?: number;
}

export const TrendChart: React.FC<TrendChartProps> = ({
  data,
  vitalType,
  normalRange,
  unit = '',
  height = 300,
}) => {
  const chartData = useMemo(() => {
    return data.map((point) => ({
      ...point,
      date: new Date(point.timestamp).toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
      }),
      time: new Date(point.timestamp).toLocaleTimeString('en-US', {
        hour: '2-digit',
        minute: '2-digit',
      }),
    }));
  }, [data]);

  const getColor = () => {
    const colors: Record<string, string> = {
      heart_rate: '#ef4444',
      blood_pressure_systolic: '#f97316',
      blood_pressure_diastolic: '#eab308',
      temperature: '#22c55e',
      oxygen_saturation: '#3b82f6',
      glucose: '#8b5cf6',
      steps: '#06b6d4',
      sleep_duration: '#6366f1',
      weight: '#ec4899',
    };
    return colors[vitalType] || '#6b7280';
  };

  if (!data.length) {
    return (
      <div className="flex items-center justify-center h-64 bg-gray-50 rounded-lg">
        <p className="text-gray-500">No data available</p>
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={chartData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id={`gradient-${vitalType}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor={getColor()} stopOpacity={0.3} />
            <stop offset="95%" stopColor={getColor()} stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
        <XAxis
          dataKey="date"
          stroke="#6b7280"
          fontSize={12}
          tickLine={false}
        />
        <YAxis
          stroke="#6b7280"
          fontSize={12}
          tickLine={false}
          tickFormatter={(value) => `${value}${unit ? ` ${unit}` : ''}`}
        />
        <Tooltip
          contentStyle={{
            backgroundColor: '#fff',
            border: '1px solid #e5e7eb',
            borderRadius: '8px',
            boxShadow: '0 4px 6px -1px rgba(0,0,0,0.1)',
          }}
          formatter={(value: number) => [`${value.toFixed(1)} ${unit}`, 'Value']}
          labelFormatter={(label, payload) => {
            if (payload?.[0]?.payload) {
              return `${payload[0].payload.date} ${payload[0].payload.time}`;
            }
            return label;
          }}
        />
        {normalRange?.min && (
          <ReferenceLine y={normalRange.min} stroke="#22c55e" strokeDasharray="5 5" />
        )}
        {normalRange?.max && (
          <ReferenceLine y={normalRange.max} stroke="#22c55e" strokeDasharray="5 5" />
        )}
        <Area
          type="monotone"
          dataKey="avg"
          stroke={getColor()}
          strokeWidth={2}
          fill={`url(#gradient-${vitalType})`}
        />
        <Line
          type="monotone"
          dataKey="min"
          stroke={getColor()}
          strokeWidth={1}
          strokeOpacity={0.5}
          dot={false}
        />
        <Line
          type="monotone"
          dataKey="max"
          stroke={getColor()}
          strokeWidth={1}
          strokeOpacity={0.5}
          dot={false}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
};

// =============================================================================
// src/components/vitals/VitalCard.tsx - Vital Summary Card
// =============================================================================

interface VitalCardProps {
  vitalType: string;
  summary: VitalSummary;
  onClick?: () => void;
}

const VITAL_DISPLAY: Record<string, { name: string; icon: string }> = {
  heart_rate: { name: 'Heart Rate', icon: '❤️' },
  blood_pressure_systolic: { name: 'Blood Pressure (Sys)', icon: '🩺' },
  blood_pressure_diastolic: { name: 'Blood Pressure (Dia)', icon: '🩺' },
  temperature: { name: 'Temperature', icon: '🌡️' },
  oxygen_saturation: { name: 'Oxygen Saturation', icon: '💨' },
  respiratory_rate: { name: 'Respiratory Rate', icon: '🫁' },
  weight: { name: 'Weight', icon: '⚖️' },
  glucose: { name: 'Blood Glucose', icon: '🩸' },
  steps: { name: 'Steps', icon: '👣' },
  sleep_duration: { name: 'Sleep Duration', icon: '😴' },
  stress_level: { name: 'Stress Level', icon: '🧘' },
  hrv: { name: 'Heart Rate Variability', icon: '💓' },
};

const STATUS_COLORS: Record<VitalStatus, string> = {
  normal: 'bg-green-100 text-green-800 border-green-200',
  low: 'bg-yellow-100 text-yellow-800 border-yellow-200',
  high: 'bg-orange-100 text-orange-800 border-orange-200',
  critical_low: 'bg-red-100 text-red-800 border-red-200',
  critical_high: 'bg-red-100 text-red-800 border-red-200',
  recorded: 'bg-gray-100 text-gray-800 border-gray-200',
};

export const VitalCard: React.FC<VitalCardProps> = ({ vitalType, summary, onClick }) => {
  const display = VITAL_DISPLAY[vitalType] || { name: vitalType, icon: '📊' };
  const statusClass = STATUS_COLORS[summary.status] || STATUS_COLORS.recorded;

  return (
    <div
      onClick={onClick}
      className={`
        bg-white rounded-xl p-6 border border-gray-200 shadow-sm
        hover:shadow-md transition-all duration-200 cursor-pointer
        ${onClick ? 'hover:border-blue-300' : ''}
      `}
    >
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-3">
          <span className="text-2xl">{display.icon}</span>
          <h3 className="font-semibold text-gray-900">{display.name}</h3>
        </div>
        <span className={`px-2 py-1 text-xs font-medium rounded-full border ${statusClass}`}>
          {summary.status}
        </span>
      </div>

      <div className="space-y-3">
        <div className="flex items-baseline gap-2">
          <span className="text-3xl font-bold text-gray-900">
            {summary.avg?.toFixed(1) || '--'}
          </span>
          <span className="text-sm text-gray-500">{summary.unit}</span>
        </div>

        <div className="grid grid-cols-3 gap-2 text-sm">
          <div>
            <span className="text-gray-500">Min</span>
            <p className="font-medium">{summary.min?.toFixed(1) || '--'}</p>
          </div>
          <div>
            <span className="text-gray-500">Max</span>
            <p className="font-medium">{summary.max?.toFixed(1) || '--'}</p>
          </div>
          <div>
            <span className="text-gray-500">Count</span>
            <p className="font-medium">{summary.count}</p>
          </div>
        </div>

        {summary.anomalies > 0 && (
          <div className="flex items-center gap-1 text-red-600 text-sm">
            <span>⚠️</span>
            <span>{summary.anomalies} anomalies detected</span>
          </div>
        )}

        {summary.last_reading && (
          <p className="text-xs text-gray-400">
            Last reading: {new Date(summary.last_reading).toLocaleString()}
          </p>
        )}
      </div>
    </div>
  );
};

// =============================================================================
// src/pages/Dashboard.tsx - Main Dashboard Page
// =============================================================================

export const Dashboard: React.FC = () => {
  const { summary, isLoading, loadSummary, loadTrends, trends } = useVitals();
  const [selectedPeriod, setSelectedPeriod] = React.useState('7d');
  const [selectedVital, setSelectedVital] = React.useState<string | null>(null);

  React.useEffect(() => {
    loadSummary(selectedPeriod);
  }, [selectedPeriod, loadSummary]);

  React.useEffect(() => {
    if (selectedVital) {
      loadTrends(selectedVital, selectedPeriod, 'daily');
    }
  }, [selectedVital, selectedPeriod, loadTrends]);

  const periods = [
    { value: '1d', label: '24h' },
    { value: '7d', label: '7 days' },
    { value: '30d', label: '30 days' },
    { value: '90d', label: '90 days' },
  ];

  if (isLoading && !summary) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 p-6">
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-gray-900">Health Dashboard</h1>
            <p className="text-gray-500">
              {summary?.last_updated
                ? `Last updated: ${new Date(summary.last_updated).toLocaleString()}`
                : 'No data yet'}
            </p>
          </div>

          <div className="flex items-center gap-2 bg-white rounded-lg p-1 border">
            {periods.map((p) => (
              <button
                key={p.value}
                onClick={() => setSelectedPeriod(p.value)}
                className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${
                  selectedPeriod === p.value
                    ? 'bg-blue-600 text-white'
                    : 'text-gray-600 hover:bg-gray-100'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {/* Summary Stats */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="bg-white rounded-xl p-6 border shadow-sm">
            <p className="text-sm text-gray-500">Total Records</p>
            <p className="text-3xl font-bold text-gray-900">{summary?.total_records || 0}</p>
          </div>
          <div className="bg-white rounded-xl p-6 border shadow-sm">
            <p className="text-sm text-gray-500">Anomalies Detected</p>
            <p className="text-3xl font-bold text-red-600">{summary?.total_anomalies || 0}</p>
          </div>
          <div className="bg-white rounded-xl p-6 border shadow-sm">
            <p className="text-sm text-gray-500">Vitals Tracked</p>
            <p className="text-3xl font-bold text-blue-600">
              {Object.keys(summary?.vitals || {}).length}
            </p>
          </div>
        </div>

        {/* Vital Cards */}
        <div>
          <h2 className="text-xl font-semibold text-gray-900 mb-4">Your Vitals</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {summary?.vitals &&
              Object.entries(summary.vitals).map(([type, data]) => (
                <VitalCard
                  key={type}
                  vitalType={type}
                  summary={data}
                  onClick={() => setSelectedVital(type)}
                />
              ))}
          </div>
        </div>

        {/* Trend Chart */}
        {selectedVital && trends[selectedVital] && (
          <div className="bg-white rounded-xl p-6 border shadow-sm">
            <h2 className="text-xl font-semibold text-gray-900 mb-4">
              {VITAL_DISPLAY[selectedVital]?.name || selectedVital} Trend
            </h2>
            <TrendChart
              data={trends[selectedVital]}
              vitalType={selectedVital}
              unit={summary?.vitals[selectedVital]?.unit}
              height={350}
            />
          </div>
        )}
      </div>
    </div>
  );
};

// =============================================================================
// src/App.tsx - Main Application
// =============================================================================

import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Provider } from 'react-redux';

const PrivateRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated } = useSelector((state: RootState) => state.auth);
  return isAuthenticated ? <>{children}</> : <Navigate to="/login" />;
};

export const App: React.FC = () => {
  return (
    <Provider store={store}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <PrivateRoute>
                <Dashboard />
              </PrivateRoute>
            }
          />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </BrowserRouter>
    </Provider>
  );
};

export default App;
