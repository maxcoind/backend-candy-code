# WebSocket API - Frontend Implementation Guide

## Overview

The WebSocket API enables real-time synchronization of payment data. When you subscribe to a topic with specific filters and viewport parameters, the server will track your current view and send incremental updates (add/update/remove/replace) to keep your table synchronized in real-time.

---

## Connection Details

**WebSocket Endpoint:** `ws://localhost:8000/ws`

**Authentication:** Required. Pass JWT access token as query parameter.

**Example Connection URL:**
```typescript
const token = localStorage.getItem('access_token');
const ws = new WebSocket(`ws://localhost:8000/ws?token=${token}`);
```

---

## Communication Protocol

### Client → Server Messages

#### 1. Subscribe to Payment Updates

Subscribe to real-time payment updates with filters and viewport parameters.

```typescript
{
  "type": "subscribe",
  "topic": "payment.updates",
  "params": {
    "filters": {
      "customer_id": 123,           // Filter by customer ID (optional)
      "amount_min": 50,             // Minimum amount (optional)
      "amount_max": 1000,           // Maximum amount (optional)
      "date_from": "2026-01-01T00:00:00Z",  // Start date (optional)
      "date_to": "2026-01-31T23:59:59Z"      // End date (optional)
    },
    "sort_by": "date",              // Sort field: "customer_id" | "amount" | "date"
    "sort_order": "desc",           // Sort order: "asc" | "desc"
    "viewport_offset": 0,           // Page offset (0-based)
    "viewport_limit": 20             // Page size (max 100)
  }
}
```

**Response (Subscription Confirmed with Initial Data):**
```json
{
  "type": "subscribed",
  "topic": "payment.updates",
  "subscription_id": "abc-123-def-456",
  "timestamp": "2026-01-16T12:00:00Z",
  "data": {
    "payments": [
      {
        "id": 100,
        "amount": 100.50,
        "date": "2026-01-16T12:00:00Z",
        "customer_id": 123
      },
      {
        "id": 99,
        "amount": 75.25,
        "date": "2026-01-15T10:00:00Z",
        "customer_id": 123
      }
    ],
    "total": 45
  }
}
```

**Error Response:**
```json
{
  "type": "error",
  "timestamp": "2026-01-16T12:00:00Z",
  "message": "Invalid topic",
  "code": "INVALID_TOPIC"
}
```

#### 2. Unsubscribe

Stop receiving updates for a topic.

```typescript
{
  "type": "unsubscribe",
  "topic": "payment.updates"
}
```

**Response:**
```json
{
  "type": "unsubscribed",
  "topic": "payment.updates",
  "subscription_id": "abc-123-def-456",
  "timestamp": "2026-01-16T12:00:00Z"
}
```

#### 3. Ping (Heartbeat)

Send a ping to keep connection alive.

```typescript
{
  "type": "ping"
}
```

**Response:**
```json
{
  "type": "pong",
  "timestamp": "2026-01-16T12:00:00Z"
}
```

---

### Server → Client Messages (Real-time Updates)

#### 1. Row Added

A new payment has been created that matches your filters and belongs in your current viewport.

```json
{
  "type": "row_added",
  "subscription_id": "abc-123-def-456",
  "timestamp": "2026-01-16T12:00:00Z",
  "data": {
    "payment": {
      "id": 101,
      "amount": 200.00,
      "date": "2026-01-16T12:30:00Z",
      "customer_id": 123
    },
    "index": 0
  }
}
```

**Action:** Insert new row at the specified `index` in your table.

#### 2. Row Updated

An existing payment in your viewport has been updated.

```json
{
  "type": "row_updated",
  "subscription_id": "abc-123-def-456",
  "timestamp": "2026-01-16T12:00:00Z",
  "data": {
    "payment": {
      "id": 99,
      "amount": 80.00,
      "date": "2026-01-15T10:00:00Z",
      "customer_id": 123
    },
    "index": 1
  }
}
```

**Action:** Update the row at the specified `index` with new payment data.

#### 3. Row Removed

A payment has been deleted or filtered out (e.g., date change makes it no longer match filters).

```json
{
  "type": "row_removed",
  "subscription_id": "abc-123-def-456",
  "timestamp": "2026-01-16T12:00:00Z",
  "data": {
    "payment_id": 99,
    "index": 1
  }
}
```

**Action:** Remove the row at the specified `index` from your table.

#### 4. Row Replaced

A payment has been removed and replaced with the next payment in sorted order.

```json
{
  "type": "row_replaced",
  "subscription_id": "abc-123-def-456",
  "timestamp": "2026-01-16T12:00:00Z",
  "data": {
    "removed_payment_id": 99,
    "added_payment": {
      "id": 95,
      "amount": 45.00,
      "date": "2026-01-10T08:00:00Z",
      "customer_id": 123
    },
    "index": 4
  }
}
```

**Action:** Replace the row at the specified `index` with the new payment data.

---

## Frontend Implementation Example

### TypeScript Example

```typescript
interface Payment {
  id: number;
  amount: number;
  date: string;
  customer_id: number;
}

interface SubscriptionParams {
  filters?: {
    customer_id?: number;
    amount_min?: number;
    amount_max?: number;
    date_from?: string;
    date_to?: string;
  };
  sort_by?: "customer_id" | "amount" | "date";
  sort_order?: "asc" | "desc";
  viewport_offset: number;
  viewport_limit: number;
}

class PaymentWebSocketClient {
  private ws: WebSocket | null = null;
  private subscriptions: Map<string, SubscriptionParams> = new Map();
  private reconnectDelay = 5000;
  private maxReconnectAttempts = 10;
  private reconnectAttempts = 0;

  constructor(private onMessage: (message: any) => void) {}

  connect() {
    const token = localStorage.getItem('access_token');
    if (!token) {
      console.error('No access token found');
      return;
    }

    this.ws = new WebSocket(`ws://localhost:8000/ws?token=${token}`);

    this.ws.onopen = () => {
      console.log('WebSocket connected');
      this.reconnectAttempts = 0;

      // Restore subscriptions (server will automatically send subscribed messages)
      for (const [topic, params] of this.subscriptions.entries()) {
        this.subscribe(topic, params);
      }
    };

    this.ws.onmessage = (event) => {
      const message = JSON.parse(event.data);
      this.handleMessage(message);
    };

    this.ws.onclose = () => {
      console.log('WebSocket disconnected');
      this.reconnect();
    };

    this.ws.onerror = (error) => {
      console.error('WebSocket error:', error);
    };
  }

  private reconnect() {
    if (this.reconnectAttempts < this.maxReconnectAttempts) {
      this.reconnectAttempts++;
      console.log(`Reconnecting in ${this.reconnectDelay}ms (attempt ${this.reconnectAttempts})`);
      setTimeout(() => this.connect(), this.reconnectDelay);
    } else {
      console.error('Max reconnection attempts reached');
    }
  }

  subscribe(topic: string, params: SubscriptionParams) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      console.error('WebSocket not connected');
      return;
    }

    const message = {
      type: 'subscribe',
      topic,
      params
    };

    this.ws.send(JSON.stringify(message));
    this.subscriptions.set(topic, params);
  }

  unsubscribe(topic: string) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      console.error('WebSocket not connected');
      return;
    }

    const message = {
      type: 'unsubscribe',
      topic
    };

    this.ws.send(JSON.stringify(message));
    this.subscriptions.delete(topic);
  }

  ping() {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      return;
    }

    this.ws.send(JSON.stringify({ type: 'ping' }));
  }

  private handleMessage(message: any) {
    switch (message.type) {
      case 'subscribed':
        console.log('Subscribed to:', message.topic);
        console.log('Initial data:', message.data.payments);
        this.onMessage(message);
        break;

      case 'row_added':
        console.log('Row added:', message.data.payment, 'at index', message.data.index);
        this.onMessage(message);
        break;

      case 'row_updated':
        console.log('Row updated:', message.data.payment, 'at index', message.data.index);
        this.onMessage(message);
        break;

      case 'row_removed':
        console.log('Row removed:', message.data.payment_id, 'at index', message.data.index);
        this.onMessage(message);
        break;

      case 'row_replaced':
        console.log('Row replaced:', message.data.removed_payment_id, 'with', message.data.added_payment);
        this.onMessage(message);
        break;

      case 'error':
        console.error('WebSocket error:', message.message, message.code);
        break;

      case 'pong':
        // Heartbeat response
        break;

      default:
        console.warn('Unknown message type:', message.type);
    }
  }

  disconnect() {
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }
}

// Usage Example
const wsClient = new PaymentWebSocketClient((message) => {
  switch (message.type) {
    case 'subscribed':
      // Load initial payments
      const payments = message.data.payments as Payment[];
      updateTable(payments);
      break;

    case 'row_added':
      const addedPayment = message.data.payment as Payment;
      const addIndex = message.data.index;
      addTableRow(addedPayment, addIndex);
      break;

    case 'row_updated':
      const updatedPayment = message.data.payment as Payment;
      const updateIndex = message.data.index;
      updateTableRow(updatedPayment, updateIndex);
      break;

    case 'row_removed':
      const removeIndex = message.data.index;
      removeTableRow(removeIndex);
      break;

    case 'row_replaced':
      const replacedPayment = message.data.added_payment as Payment;
      const replaceIndex = message.data.index;
      replaceTableRow(replacedPayment, replaceIndex);
      break;
  }
});

// Connect to WebSocket
wsClient.connect();

// Subscribe to payment updates
wsClient.subscribe('payment.updates', {
  filters: {
    customer_id: 123,
    amount_min: 50
  },
  sort_by: 'date',
  sort_order: 'desc',
  viewport_offset: 0,
  viewport_limit: 20
});

// Send heartbeat every 30 seconds
setInterval(() => wsClient.ping(), 30000);
```

### React Example (Hook)

```typescript
import { useEffect, useRef, useState } from 'react';

interface Payment {
  id: number;
  amount: number;
  date: string;
  customer_id: number;
}

interface SubscriptionParams {
  filters?: {
    customer_id?: number;
    amount_min?: number;
    amount_max?: number;
    date_from?: string;
    date_to?: string;
  };
  sort_by?: "customer_id" | "amount" | "date";
  sort_order?: "asc" | "desc";
  viewport_offset: number;
  viewport_limit: number;
}

export function usePaymentWebSocket(params: SubscriptionParams) {
  const wsRef = useRef<WebSocket | null>(null);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [isConnected, setIsConnected] = useState<boolean>(false);
  const [subscriptionId, setSubscriptionId] = useState<string | null>(null);

  useEffect(() => {
    const token = localStorage.getItem('access_token');
    if (!token) {
      console.error('No access token found');
      return;
    }

    const ws = new WebSocket(`ws://localhost:8000/ws?token=${token}`);
    wsRef.current = ws;

    ws.onopen = () => {
      console.log('WebSocket connected');
      setIsConnected(true);

      // Subscribe to payment updates
      const subscribeMessage = {
        type: 'subscribe',
        topic: 'payment.updates',
        params
      };
      ws.send(JSON.stringify(subscribeMessage));
    };

    ws.onmessage = (event) => {
      const message = JSON.parse(event.data);

      switch (message.type) {
        case 'subscribed':
          setSubscriptionId(message.subscription_id);
          setPayments(message.data.payments);
          setTotal(message.data.total);
          break;

        case 'row_added':
          setPayments(prev => {
            const newPayments = [...prev];
            newPayments.splice(message.data.index, 0, message.data.payment);
            return newPayments;
          });
          break;

        case 'row_updated':
          setPayments(prev => {
            const newPayments = [...prev];
            newPayments[message.data.index] = message.data.payment;
            return newPayments;
          });
          break;

        case 'row_removed':
          setPayments(prev => {
            const newPayments = [...prev];
            newPayments.splice(message.data.index, 1);
            return newPayments;
          });
          break;

        case 'row_replaced':
          setPayments(prev => {
            const newPayments = [...prev];
            newPayments[message.data.index] = message.data.added_payment;
            return newPayments;
          });
          break;

        case 'error':
          console.error('WebSocket error:', message.message);
          break;
      }
    };

    ws.onclose = () => {
      console.log('WebSocket disconnected');
      setIsConnected(false);
    };

    ws.onerror = (error) => {
      console.error('WebSocket error:', error);
    };

    return () => {
      ws.close();
    };
  }, [params]);

  return { payments, total, isConnected, subscriptionId };
}

// Usage in component
function PaymentTable() {
  const { payments, total, isConnected } = usePaymentWebSocket({
    filters: { customer_id: 123 },
    sort_by: 'date',
    sort_order: 'desc',
    viewport_offset: 0,
    viewport_limit: 20
  });

  return (
    <div>
      <div>Connection: {isConnected ? 'Connected' : 'Disconnected'}</div>
      <div>Total: {total}</div>
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Amount</th>
            <th>Date</th>
            <th>Customer ID</th>
          </tr>
        </thead>
        <tbody>
          {payments.map(payment => (
            <tr key={payment.id}>
              <td>{payment.id}</td>
              <td>${payment.amount.toFixed(2)}</td>
              <td>{new Date(payment.date).toLocaleString()}</td>
              <td>{payment.customer_id}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
```

---

## Important Notes

### 1. Authentication
- You must provide a valid JWT access token in the query parameter.
- Token is verified on connection and on subscribe.
- Unauthenticated connections are rejected.

### 2. Subscription Limits
- Maximum 10 subscriptions per user.
- Maximum viewport limit is 100 rows.

### 3. Reconnection
- Server stores subscriptions in the database for up to 1 hour.
- When you reconnect with the same token, subscriptions are automatically restored.
- Initial viewport data is sent on reconnection.

### 4. Event Order
- The server processes events in the order they occur.
- Multiple updates to the same payment may result in multiple events.

### 5. Pagination
- Use `viewport_offset` and `viewport_limit` to implement pagination.
- When changing pages, unsubscribe and resubscribe with new offset.
- Or send a new subscribe message for the same topic (will replace previous subscription).

### 6. Filtering
- All filters are optional.
- Filters are applied using AND logic.
- Date filters must be in ISO 8601 format with timezone.

### 7. Sorting
- Supported sort fields: `customer_id`, `amount`, `date`
- Default sort: `date` descending

### 8. Error Codes
- `INVALID_TOPIC`: Topic name not recognized
- `AUTH_REQUIRED`: Authentication required
- `MAX_SUBSCRIPTIONS`: Maximum subscriptions reached
- `INVALID_VIEWPORT_LIMIT`: Viewport limit exceeds maximum
- `INVALID_FORMAT`: Message format is invalid

---

## Testing

### WebSocket Testing Tools
- **wscat**: `wscat -c "ws://localhost:8000/ws?token=YOUR_TOKEN"`
- **Postman**: New WebSocket request
- **Browser Console**: Use the JavaScript WebSocket API directly

### Example Test Flow

1. **Connect**
```javascript
const ws = new WebSocket('ws://localhost:8000/ws?token=YOUR_JWT_TOKEN');
```

2. **Subscribe**
```javascript
ws.send(JSON.stringify({
  type: 'subscribe',
  topic: 'payment.updates',
  params: {
    filters: { customer_id: 123 },
    sort_by: 'date',
    sort_order: 'desc',
    viewport_offset: 0,
    viewport_limit: 10
  }
}));
```

3. **Create Payment via REST API**
```bash
curl -X POST "http://localhost:8000/api/v1/payments/" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"amount": 100.50, "date": "2026-01-16T12:00:00Z"}'
```

4. **Observe WebSocket Message**
You should receive a `row_added` event with the new payment.

---

## Common Issues

### Issue: Connection rejected
**Cause:** Invalid or expired JWT token.
**Solution:** Refresh token and reconnect.

### Issue: No events received
**Cause:** Filters don't match any payments, or viewport is outside result range.
**Solution:** Check filters and offset/limit parameters.

### Issue: Duplicate rows
**Cause:** Multiple subscriptions to the same topic.
**Solution:** Unsubscribe before subscribing again with new parameters.

### Issue: Stale data after reconnect
**Cause:** Subscription expired (older than 1 hour).
**Solution:** Resubscribe with desired parameters.

---

## Support

For issues or questions about the WebSocket API, please refer to the backend API documentation or contact the backend team.
