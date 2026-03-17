import React, { useState } from 'react';
import { useKeycloak } from '@react-keycloak/web';

interface ReportRow {
  user_id: number;
  email: string;
  customer_name: string;
  country: string;
  period_start: string | null;
  total_signals: number;
  avg_amplitude: number | null;
  max_amplitude: number | null;
  prosthesis_types: string;
}

interface ReportsResponse {
  message?: string;
  reports: ReportRow[];
}

const ReportPage: React.FC = () => {
  const { keycloak, initialized } = useKeycloak();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<ReportsResponse | null>(null);

  const downloadReport = async () => {
    if (!keycloak?.token) {
      setError('Необходима авторизация');
      return;
    }

    try {
      setLoading(true);
      setError(null);
      setData(null);

      const response = await fetch(`${process.env.REACT_APP_API_URL}/reports`, {
        headers: {
          'Authorization': `Bearer ${keycloak.token}`,
        },
      });

      if (!response.ok) {
        if (response.status === 401) {
          setError('Сессия истекла. Войдите снова.');
          return;
        }
        const errBody = await response.json().catch(() => ({}));
        setError(errBody.detail || `Ошибка ${response.status}`);
        return;
      }

      const json: ReportsResponse = await response.json();
      setData(json);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ошибка запроса');
    } finally {
      setLoading(false);
    }
  };

  if (!initialized) {
    return <div>Loading...</div>;
  }

  if (!keycloak.authenticated) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen bg-gray-100">
        <button
          onClick={() => keycloak.login()}
          className="px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600"
        >
          Login
        </button>
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center justify-center min-h-screen bg-gray-100">
      <div className="p-8 bg-white rounded-lg shadow-md max-w-4xl w-full">
        <h1 className="text-2xl font-bold mb-6">Отчёт по работе протеза</h1>
        <p className="text-gray-600 mb-4">
          Данные формируются по расписанию (ETL). Доступен только ваш отчёт.
        </p>
        <button
          onClick={downloadReport}
          disabled={loading}
          className={`px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600 ${
            loading ? 'opacity-50 cursor-not-allowed' : ''
          }`}
        >
          {loading ? 'Загрузка...' : 'Получить отчёт'}
        </button>

        {error && (
          <div className="mt-4 p-4 bg-red-100 text-red-700 rounded">
            {error}
          </div>
        )}

        {data && (
          <div className="mt-6">
            {data.message && (
              <p className="text-gray-600 mb-2">{data.message}</p>
            )}
            {data.reports && data.reports.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="min-w-full border border-gray-300">
                  <thead>
                    <tr className="bg-gray-200">
                      <th className="border px-2 py-1 text-left">Период</th>
                      <th className="border px-2 py-1 text-left">Сигналов</th>
                      <th className="border px-2 py-1 text-left">Ср. амплитуда</th>
                      <th className="border px-2 py-1 text-left">Макс. амплитуда</th>
                      <th className="border px-2 py-1 text-left">Типы протезов</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.reports.map((r, i) => (
                      <tr key={i} className="bg-white">
                        <td className="border px-2 py-1">{r.period_start ?? '—'}</td>
                        <td className="border px-2 py-1">{r.total_signals}</td>
                        <td className="border px-2 py-1">{r.avg_amplitude ?? '—'}</td>
                        <td className="border px-2 py-1">{r.max_amplitude ?? '—'}</td>
                        <td className="border px-2 py-1">{r.prosthesis_types || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-gray-500 mt-2">Нет данных за обработанные периоды.</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export default ReportPage;