"""Front desk agent: routes callers to the right team and answers simple questions."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Awaitable, Callable, Optional

from livekit.agents import Agent, AgentTask, RunContext, ToolError, function_tool

logger = logging.getLogger("front-desk")

LOOKUP_LATENCY = 3.0
MAX_ATTEMPTS = 3


# ---------------------------------------------------------------- data


class Tier(str, Enum):
    BASIC = "basic"
    PLUS = "plus"


@dataclass
class Customer:
    id: str
    name: str
    tier: Tier = Tier.BASIC
    balance_cents: int = 0
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Order:
    number: str
    status: str
    days_since_delivery: int

    @property
    def returnable(self) -> bool:
        return self.days_since_delivery <= 30


@dataclass
class TransferResult:
    agent: Optional[Agent]
    message: str


class UpstreamError(Exception):
    pass


CUSTOMER = Customer("C-1042", "Jordan Pell", Tier.PLUS, 8450, ["autopay"])
ORDERS = {"A-7781": Order("A-7781", "delivered", 12)}
STORE_HOURS = {"weekday": "9 AM to 7 PM", "weekend": "10 AM to 4 PM"}
RX = {"RX-300": {"drug": "lisinopril", "refills": 2}, "RX-301": {"drug": "metformin", "refills": 0}}


# ---------------------------------------------------------------- next agents


class BillingAgent(Agent):
    def __init__(self, customer: Optional[Customer] = None) -> None:
        who = f" The caller is {customer.name}." if customer else ""
        super().__init__(instructions=f"You handle invoices and payments.{who}")


class SchedulingAgent(Agent):
    def __init__(self, slots: Optional[list[str]] = None) -> None:
        super().__init__(instructions=f"You book appointments. Open slots: {slots or 'ask the caller'}.")


class PharmacyAgent(Agent):
    def __init__(self, note: str = "") -> None:
        super().__init__(instructions=f"You help with prescriptions. {note}".strip())


class ReturnsAgent(Agent):
    def __init__(self, order: Optional[Order] = None) -> None:
        super().__init__(instructions=f"You process returns. Order: {order.number if order else 'unknown'}.")


class SalesAgent(Agent):
    def __init__(self) -> None:
        super().__init__(instructions="You explain plans and pricing.")


class TechSupportAgent(Agent):
    def __init__(self, level: int = 1) -> None:
        super().__init__(instructions=f"You are level {level} technical support.")


class NurseLineAgent(Agent):
    def __init__(self) -> None:
        super().__init__(instructions="You are the nurse line intake assistant.")


class ClaimsAgent(Agent):
    def __init__(self) -> None:
        super().__init__(instructions="You take insurance claims.")


class RetentionAgent(Agent):
    def __init__(self) -> None:
        super().__init__(instructions="You talk to customers who want to cancel.")


class SpanishAgent(Agent):
    def __init__(self) -> None:
        super().__init__(instructions="Atiende al cliente en español.")


class ReservationsAgent(Agent):
    def __init__(self) -> None:
        super().__init__(instructions="You take table reservations.")


class DispatchAgent(Agent):
    def __init__(self) -> None:
        super().__init__(instructions="You dispatch roadside assistance.")


class GenericAgent(Agent):
    def __init__(self, team: str) -> None:
        super().__init__(instructions=f"You are the {team} team. Help the caller.")


# ---------------------------------------------------------------- tasks


class VerifyIdentityTask(AgentTask[bool]):
    def __init__(self) -> None:
        super().__init__(instructions="Ask for the caller's date of birth and zip code.")

    @function_tool
    async def identity_confirmed(self) -> None:
        """Call when both answers match."""
        self.complete(True)


class CollectAddressTask(AgentTask[str]):
    def __init__(self, purpose: str = "delivery") -> None:
        super().__init__(instructions=f"Collect a {purpose} address and read it back.")

    @function_tool
    async def save_address(self, address: str) -> None:
        """Save the confirmed address."""
        self.complete(address)


class ConsentTask(AgentTask[bool]):
    def __init__(self) -> None:
        super().__init__(instructions="Ask whether the call may be recorded.")

    @function_tool
    async def record_consent(self, agreed: bool) -> None:
        """Record the caller's answer."""
        self.complete(agreed)


class SurveyTask(AgentTask[int]):
    def __init__(self) -> None:
        super().__init__(instructions="Ask for a satisfaction score from 1 to 5.")

    @function_tool
    async def record_score(self, score: int) -> None:
        """Record the score."""
        self.complete(score)


class PickSlotTask(AgentTask[str]):
    def __init__(self, slots: list[str]) -> None:
        super().__init__(instructions=f"Help the caller pick one of: {', '.join(slots)}.")

    @function_tool
    async def choose_slot(self, slot: str) -> None:
        """Save the chosen slot."""
        self.complete(slot)


class CollectCallbackTask(AgentTask[str]):
    def __init__(self) -> None:
        super().__init__(instructions="Collect a callback number, digit by digit.")

    @function_tool
    async def save_number(self, number: str) -> None:
        """Save the number."""
        self.complete(number)


# ---------------------------------------------------------------- module helpers


async def fetch_customer(customer_id: str = CUSTOMER.id) -> Customer:
    await asyncio.sleep(LOOKUP_LATENCY)
    logger.debug("crm lookup %s", customer_id)
    return CUSTOMER


async def fetch_order(number: str) -> Order:
    await asyncio.sleep(LOOKUP_LATENCY)
    try:
        return ORDERS[number]
    except KeyError:
        raise UpstreamError(f"no such order {number}") from None


async def with_retries(fn: Callable[[int], Awaitable[Any]], attempts: int = MAX_ATTEMPTS) -> Any:
    last: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            return await fn(attempt)
        except UpstreamError as e:
            last = e
            logger.warning("attempt %d/%d failed: %s", attempt, attempts, e)
            await asyncio.sleep(0.2 * attempt)
    assert last is not None
    raise last


def lock_turn(ctx: RunContext) -> None:
    """Make sure the caller can't cut off the current turn."""
    ctx.disallow_interruptions()


def hand_to(agent: Agent, line: str) -> tuple[Agent, str]:
    logger.info("handing over to %s", type(agent).__name__)
    return agent, line


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def uninterruptible(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
    @functools.wraps(fn)
    async def wrapper(self: Any, ctx: RunContext) -> Any:
        ctx.disallow_interruptions()
        return await fn(self, ctx)

    return wrapper


def audited(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
    @functools.wraps(fn)
    async def wrapper(self: Any, ctx: RunContext) -> Any:
        logger.info("tool start: %s", fn.__name__)
        try:
            return await fn(self, ctx)
        finally:
            logger.info("tool end: %s", fn.__name__)

    return wrapper


@contextlib.asynccontextmanager
async def protected_turn(ctx: RunContext):
    ctx.disallow_interruptions()
    yield


# ---------------------------------------------------------------- base classes


class RoutingMixin:
    """Shared transfer plumbing."""

    transfers: list[str]

    def _route(self, name: str) -> Agent:
        self.transfers.append(name)
        return GenericAgent(name)

    async def _transfer(self, ctx: RunContext, agent: Agent, reason: str) -> tuple[Agent, str]:
        ctx.disallow_interruptions()
        self.transfers.append(reason)
        await self._write_audit(reason)
        return agent, f"Transferring you for {reason}."

    async def _soft_transfer(self, agent: Agent, reason: str) -> Agent:
        await self._write_audit(reason)
        self.transfers.append(reason)
        return agent

    async def _write_audit(self, reason: str) -> None:
        await asyncio.sleep(0.3)
        logger.info("audit: %s", reason)


class DeskBase(RoutingMixin, Agent):
    def __init__(self, *, instructions: str) -> None:
        super().__init__(instructions=instructions)
        self.transfers = []
        self.customer: Optional[Customer] = None
        self.verified = False
        self.locked = False

    async def _load_customer(self) -> Customer:
        if self.customer is None:
            self.customer = await fetch_customer()
        return self.customer

    async def _open_slots(self) -> list[str]:
        await asyncio.sleep(LOOKUP_LATENCY)
        return ["Tuesday 10:30", "Wednesday 2:00", "Friday 9:15"]

    def _hold_floor(self) -> None:
        speech = self.session.current_speech
        if speech is not None:
            speech.allow_interruptions = False

    async def _run_verification(self) -> bool:
        if not self.verified:
            self.verified = await VerifyIdentityTask()
        return self.verified


# ---------------------------------------------------------------- the desk


class Desk(DeskBase):
    def __init__(self) -> None:
        super().__init__(
            instructions=(
                "You are the front desk. Work out what the caller needs, answer simple questions "
                "yourself and transfer everything else. Say one short sentence before a transfer."
            )
        )

    # -- transfers

    @function_tool
    async def transfer_to_billing(self) -> Agent:
        """Transfer the caller to billing for invoices, charges or payments."""
        return BillingAgent()

    @function_tool
    async def transfer_to_scheduling(self, ctx: RunContext) -> tuple[Agent, str]:
        """Transfer the caller to scheduling to book or move an appointment."""
        ctx.disallow_interruptions()
        return SchedulingAgent(), "One moment, connecting you to scheduling."

    @function_tool
    async def transfer_to_sales(self, ctx: RunContext) -> tuple[Agent, str]:
        """Transfer to sales when the caller asks about plans or pricing."""
        logger.info("sales transfer, call_id=%s", ctx.function_call.call_id)
        return SalesAgent(), "Transferring to sales."

    @function_tool
    async def transfer_to_pharmacy(self) -> str:
        """Connect the caller to the pharmacy team."""
        self.session.update_agent(PharmacyAgent())
        return "The pharmacy team is on the line now."

    @function_tool
    async def transfer_to_nurse_line(self, ctx: RunContext) -> Agent:
        """Use when the caller describes symptoms and wants to talk to a nurse."""
        lock_turn(ctx)
        self.transfers.append("nurse")
        return NurseLineAgent()

    @function_tool
    async def transfer_to_claims(self, ctx: RunContext) -> tuple[Agent, str]:
        """Transfer the caller to the claims department."""
        return await self._transfer(ctx, ClaimsAgent(), "a new claim")

    @function_tool
    async def transfer_to_retention(self) -> Agent:
        """Caller wants to cancel their plan."""
        return await self._soft_transfer(RetentionAgent(), "cancellation")

    @function_tool
    async def switch_to_spanish(self, ctx: RunContext) -> Agent:
        """Switch to the Spanish speaking agent."""
        await asyncio.sleep(0)  # let the current sentence get going
        ctx.disallow_interruptions()
        return SpanishAgent()

    @function_tool
    async def transfer_to_reservations(self):
        """Send the caller to the reservations desk."""
        return hand_to(ReservationsAgent(), "Let me get you to reservations.")

    @function_tool
    @uninterruptible
    async def request_roadside_help(self, ctx: RunContext) -> Agent:
        """Caller is stranded and needs a tow truck or a jump start."""
        return DispatchAgent()

    @function_tool
    async def transfer_to_manager(self, ctx: RunContext) -> Agent:
        """Escalate to a manager when the caller asks for one."""
        ctx.speech_handle.allow_interruptions = False
        return self._route("manager")

    @function_tool
    @audited
    async def transfer_to_legal(self, ctx: RunContext) -> Agent:
        """Transfer legal requests, subpoenas and record requests."""
        return self._route("legal")

    @function_tool
    async def transfer_to_hr(self, ctx: RunContext) -> str:
        """Transfer current employees to human resources."""
        ctx.disallow_interruptions()
        ctx.session.update_agent(GenericAgent("human resources"))
        return "Connected to human resources."

    @function_tool
    async def transfer_to_tech_support(self, ctx: RunContext) -> tuple[Agent, str]:
        """Transfer the caller to technical support."""
        if self.locked:
            ctx.disallow_interruptions()
        level = 2 if "escalated" in self.transfers else 1
        return TechSupportAgent(level), f"Connecting you to level {level} support."

    # -- transfers that need a look-up first

    @function_tool
    async def dispute_charge(self, ctx: RunContext) -> tuple[Agent, str]:
        """Caller disagrees with a charge. Pulls up the account and transfers to billing."""
        ctx.disallow_interruptions()
        customer = await self._load_customer()
        return BillingAgent(customer), f"I have your account, the balance is {money(customer.balance_cents)}."

    @function_tool
    async def start_return(self) -> Agent | str:
        """Start a return for the caller's most recent order."""
        try:
            order = await fetch_order("A-7781")
        except UpstreamError:
            logger.exception("order lookup failed")
            return "I couldn't find that order."
        if not order.returnable:
            return "That order is outside of the 30 day return window."
        return ReturnsAgent(order)

    @function_tool
    async def refill_prescription(self, ctx: RunContext) -> Any:
        """Refill the caller's prescription; hands over to the pharmacy if it can be refilled."""
        rx = await self._lookup_rx("RX-300")
        if rx["refills"] < 1:
            raise ToolError("No refills left, the doctor has to renew it.")
        ctx.disallow_interruptions()
        return PharmacyAgent(f"Refill {rx['drug']}."), f"I found your {rx['drug']} prescription."

    async def _lookup_rx(self, number: str) -> dict[str, Any]:
        await asyncio.sleep(LOOKUP_LATENCY)
        return RX[number]

    @function_tool
    async def reschedule_appointment(self, ctx: RunContext) -> Agent:
        """Move the caller's existing appointment to another day."""
        async with protected_turn(ctx):
            slots, customer = await asyncio.gather(self._open_slots(), self._load_customer())
        logger.info("%s has %d slots", customer.id, len(slots))
        return SchedulingAgent(slots)

    @function_tool
    async def report_outage(self) -> tuple[Agent, str]:
        """Caller reports that their service is down."""

        async def check(attempt: int) -> str:
            await asyncio.sleep(1.2)
            if attempt < 2:
                raise UpstreamError("status page timed out")
            return "degraded"

        status = await with_retries(check)
        return TechSupportAgent(level=2), f"Our network is {status} in your area, connecting you to a specialist."

    @function_tool
    async def upgrade_plan(self, ctx: RunContext) -> str:
        """Upgrade the caller's plan."""
        customer = await self._load_customer()
        target: Agent = SalesAgent() if customer.tier is Tier.BASIC else RetentionAgent()
        self.session.update_agent(target)
        return f"{customer.name} is on the {customer.tier.value} plan. A plan specialist is taking over."

    @function_tool
    async def file_warranty_claim(self, ctx: RunContext) -> Agent | str:
        """File a warranty claim for a delivered product."""
        try:
            ctx.disallow_interruptions()
        except RuntimeError:
            return "The caller spoke, listen to them first."
        try:
            order = await asyncio.wait_for(fetch_order("A-7781"), timeout=5)
        except (asyncio.TimeoutError, UpstreamError):
            return "The order system isn't answering, please try again in a minute."
        return self._route(f"warranty ({order.number})")

    @function_tool
    async def find_specialist(self) -> TransferTuple | str:
        """Find the right specialist for the caller and transfer them."""
        result = await self._pick_specialist()
        if result.agent is None:
            return result.message
        return result.agent, result.message

    async def _pick_specialist(self) -> TransferResult:
        await asyncio.sleep(2.5)
        for specialty, free in (("dermatology", False), ("cardiology", True)):
            if free:
                return TransferResult(self._route(specialty), f"{specialty.title()} is available now.")
        return TransferResult(None, "Nobody is available right now.")

    @function_tool
    async def report_lost_package(self, ctx: RunContext) -> tuple[Agent, str]:
        """Report a package that never arrived."""
        lookup = asyncio.create_task(fetch_order("A-7781"))
        self._hold_floor()
        order = await lookup
        return ReturnsAgent(order), f"Carrier shows {order.number} as {order.status}. Let me get the shipping desk."

    @function_tool
    async def report_fraud(self, ctx: RunContext) -> tuple[Agent, str]:
        """Caller sees activity on their account they don't recognise."""
        await self._freeze_account(ctx)
        return self._route("fraud"), "Your account is frozen, here is our fraud team."

    async def _freeze_account(self, ctx: RunContext) -> None:
        await asyncio.sleep(2)
        self.locked = True
        ctx.disallow_interruptions()

    # -- tasks

    @function_tool
    async def verify_identity(self) -> str:
        """Verify who the caller is before discussing account details."""
        ok = await VerifyIdentityTask()
        self.verified = ok
        return "Verified." if ok else "Could not verify the caller."

    @function_tool
    async def update_address(self, ctx: RunContext) -> str:
        """Change the delivery address on the account."""
        ctx.disallow_interruptions()
        address = await CollectAddressTask()
        return f"Address updated to {address}."

    @function_tool
    async def book_appointment(self, ctx: RunContext) -> str:
        """Book a new appointment: finds open slots and lets the caller pick."""
        slots = await self._open_slots()
        slot = await PickSlotTask(slots)
        return f"You're booked for {slot}."

    @function_tool
    async def ask_recording_consent(self, ctx: RunContext) -> str:
        """Ask for permission to record the call."""
        lock_turn(ctx)
        agreed = await ConsentTask()
        logger.info("recording consent: %s", agreed)
        return "Recording is on." if agreed else "This call is not recorded."

    @function_tool
    async def request_callback(self) -> str:
        """Caller wants to be called back later."""
        try:
            number = await CollectCallbackTask()
        except ToolError as e:
            logger.warning("callback task ended early: %s", e)
            return "No callback was scheduled."
        return f"We'll call {number} back within the hour."

    @function_tool
    async def change_payment_method(self, ctx: RunContext) -> Agent | str:
        """Change how the caller pays. Verifies them first."""
        if not await self._run_verification():
            return "I can't change that without verifying you."
        ctx.disallow_interruptions()
        return BillingAgent(self.customer)

    @function_tool
    async def take_survey(self, ctx: RunContext) -> str:
        """Run the short satisfaction survey at the end of the call."""
        customer = await self._load_customer()
        ctx.disallow_interruptions()
        score = await SurveyTask()
        return f"Thanks {customer.name}, recorded a {score}."

    @function_tool
    async def schedule_pickup(self, ctx: RunContext) -> str:
        """Schedule a courier pickup for a return."""
        ctx.disallow_interruptions()
        order = await fetch_order("A-7781")
        address = await CollectAddressTask(purpose="pickup")
        return f"Courier booked for {order.number} at {address}."

    # -- plain look-ups

    @function_tool
    async def get_store_hours(self) -> str:
        """Get the opening hours."""
        return ", ".join(f"{day}: {hours}" for day, hours in STORE_HOURS.items())

    @function_tool
    async def get_account_balance(self, ctx: RunContext) -> str:
        """Look up the caller's current balance."""
        customer = await self._load_customer()
        return f"The balance is {money(customer.balance_cents)}."

    @function_tool
    async def get_order_status(self) -> dict[str, Any]:
        """Look up the status of the latest order."""
        order = await fetch_order("A-7781")
        return {"order": order.number, "status": order.status, "returnable": order.returnable}

    @function_tool
    async def list_open_slots(self) -> list[str]:
        """List the next open appointment slots without booking one."""
        return await self._open_slots()

    @function_tool
    async def check_refills(self) -> str:
        """Check how many refills are left on each prescription."""
        await asyncio.sleep(1.5)
        return "; ".join(f"{rx['drug']}: {rx['refills']} left" for rx in RX.values())

    @function_tool
    async def send_receipt(self, ctx: RunContext) -> str:
        """Email a copy of the last receipt to the address on file."""
        ctx.disallow_interruptions()
        await asyncio.sleep(2)
        return "The receipt is on its way."

    @function_tool
    async def get_wait_time(self) -> str:
        """Tell the caller how long the queue for a live person is."""
        try:
            await asyncio.wait_for(asyncio.sleep(LOOKUP_LATENCY), timeout=1.5)
        except asyncio.TimeoutError:
            return "The queue system is slow right now; usually it's about ten minutes."
        return "About four minutes."

    @function_tool
    async def get_return_policy(self) -> str:
        """Explain the return policy."""
        return "Unused items can be returned within 30 days of delivery for a full refund."


TransferTuple = tuple[Agent, str]
