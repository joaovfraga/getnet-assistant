// Session state (data-model §6, research R6): one current conversation, every execution of the
// session and the handoff protocols observed. Browser memory only: a reload loses it.
import {
  createContext,
  createElement,
  useCallback,
  useContext,
  useMemo,
  useReducer,
  useRef,
} from "react";
import { postChat } from "@/api/client";
import { buildHistory } from "@/lib/history";
import { uuidv4 } from "@/lib/utils";

export function newConversation(customer, id = uuidv4()) {
  return { id, customer, turns: [], pending: false };
}

export function initialState(customer) {
  return { conversation: newConversation(customer), executions: [], handoffs: [] };
}

function observeHandoff(handoffs, execution) {
  const handoff = execution.outcome.type === "ok" ? execution.outcome.response?.handoff : null;
  if (!handoff?.protocol) return handoffs;
  const seen = handoffs.some(
    (h) => h.customerId === execution.customerId && h.protocol === handoff.protocol,
  );
  if (seen) return handoffs;
  return [
    ...handoffs,
    { customerId: execution.customerId, protocol: handoff.protocol, created: !!handoff.created },
  ];
}

export function sessionReducer(state, action) {
  switch (action.type) {
    case "customer": {
      // A change of customer always starts a new, empty conversation (FR-012). The id comes
      // in the action so the reducer stays pure.
      if (action.customer.id === state.conversation.customer.id && !action.force) {
        // Same ID (for example typed, then picked from the list): same conversation
        return { ...state, conversation: { ...state.conversation, customer: action.customer } };
      }
      return { ...state, conversation: newConversation(action.customer, action.conversationId) };
    }
    case "sent": {
      const conversation = state.conversation;
      if (conversation.id !== action.conversationId || conversation.pending) return state;
      return {
        ...state,
        conversation: {
          ...conversation,
          pending: true,
          turns: [...conversation.turns, { message: action.message, execution: null }],
        },
      };
    }
    case "settled": {
      const { execution } = action;
      // Every attempt is an execution, whatever conversation it belonged to
      const next = {
        ...state,
        executions: [...state.executions, execution],
        handoffs: observeHandoff(state.handoffs, execution),
      };
      const conversation = state.conversation;
      if (conversation.id !== execution.conversationId) return next; // stale: not appended
      const turns = conversation.turns.slice();
      const last = turns.length - 1;
      if (last >= 0 && turns[last].execution === null) {
        turns[last] = { ...turns[last], execution };
      }
      return { ...next, conversation: { ...conversation, pending: false, turns } };
    }
    default:
      return state;
  }
}

/**
 * Send one message in the current conversation. Store-agnostic (`getState`, `dispatch`) so it
 * is testable without React. Returns false, sending nothing, while a reply is pending.
 */
export async function sendMessage(
  { getState, dispatch, post = postChat, now = () => Date.now(), makeId = uuidv4 },
  message,
) {
  const { conversation } = getState();
  const text = typeof message === "string" ? message.trim() : "";
  if (!text || conversation.pending) return false;
  const history = buildHistory(conversation.turns);
  const sentAt = now();
  dispatch({ type: "sent", conversationId: conversation.id, message: text });
  const outcome = await post({ message: text, user_id: conversation.customer.id, history });
  dispatch({
    type: "settled",
    execution: {
      id: makeId(),
      conversationId: conversation.id,
      customerId: conversation.customer.id,
      message: text,
      sentAt,
      elapsedMs: Math.max(0, now() - sentAt),
      outcome,
    },
  });
  return true;
}

const SessionContext = createContext(null);

export function SessionProvider({ initialCustomer, post, children }) {
  const [state, dispatch] = useReducer(sessionReducer, initialCustomer, initialState);
  const ref = useRef(state);
  ref.current = state;

  const send = useCallback(
    (message) => {
      const getState = () => ref.current;
      // Keep `ref` current between the two dispatches, before React re-renders
      const tracked = (action) => {
        ref.current = sessionReducer(ref.current, action);
        dispatch(action);
      };
      return sendMessage({ getState, dispatch: tracked, ...(post ? { post } : {}) }, message);
    },
    [post],
  );
  const setCustomer = useCallback((customer) => {
    const action = { type: "customer", customer, conversationId: uuidv4() };
    ref.current = sessionReducer(ref.current, action);
    dispatch(action);
  }, []);

  // New session: same customer, new empty conversation, through the customer-change path
  const newChat = useCallback(() => {
    const action = {
      type: "customer",
      customer: ref.current.conversation.customer,
      conversationId: uuidv4(),
      force: true,
    };
    ref.current = sessionReducer(ref.current, action);
    dispatch(action);
  }, []);

  const value = useMemo(
    () => ({ state, send, setCustomer, newChat }),
    [state, send, setCustomer, newChat],
  );
  return createElement(SessionContext.Provider, { value }, children);
}

export function useSession() {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside SessionProvider");
  return value;
}
